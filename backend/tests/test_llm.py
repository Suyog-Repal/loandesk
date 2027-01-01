import json

import httpx
import pytest
from pydantic import BaseModel

from app.config import Settings
from app.extraction import SlipPage, StatementPage
from app.llm import Call, FallbackProvider, GeminiProvider, GroqProvider, LLMError, LLMUnavailable, get_provider
from app.notes import NoteAnswer


class Out(BaseModel):
    value: int


def reply(content, finish="stop"):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}, "finish_reason": finish}]})


def provider_with(kind, *responses, quick=False):
    sent, waits, queue = [], [], list(responses)

    def handle(request):
        sent.append(request)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    provider = kind("secret", f"{kind.name}-m", httpx.Client(transport=httpx.MockTransport(handle)), waits.append, quick=quick)
    return provider, sent, waits


def groq(*responses):
    return provider_with(GroqProvider, *responses)


GOOD = '{"value": 1}'


def test_the_request_asks_for_a_strict_schema():
    provider, sent, _ = groq(reply(GOOD))
    assert provider.complete("rules", "text", Out) == Out(value=1)
    body = json.loads(sent[0].content)
    assert sent[0].headers["authorization"] == "Bearer secret" and "secret" not in str(body)
    assert [m["role"] for m in body["messages"]] == ["system", "user"]
    assert body["response_format"]["json_schema"]["strict"] is True and "tools" not in body


@pytest.mark.parametrize("responses, waits", [
    ([httpx.ReadTimeout("slow"), reply(GOOD)], [1]),
    ([httpx.Response(503), httpx.Response(500), reply(GOOD)], [1, 2]),
    ([httpx.Response(429, headers={"retry-after": "31"}), reply(GOOD)], [31]),
    ([reply("not json"), reply(GOOD)], []),
    ([httpx.Response(400, json={"error": {"code": "json_validate_failed"}}), reply(GOOD)], []),
])
def test_temporary_errors_and_invalid_answers_are_retried(responses, waits):
    provider, _, slept = groq(*responses)
    assert provider.complete("s", "c", Out).value == 1
    assert slept == waits


@pytest.mark.parametrize("responses, message", [
    ([httpx.ConnectError("down")] * 3, "could not be reached"), ([httpx.Response(500)] * 3, "HTTP 500"),
    ([httpx.Response(429)] * 6, "usage limit"), ([httpx.Response(429, headers={"retry-after": "3600"})], "usage limit"),
    ([httpx.Response(401, text="bad key secret")], "HTTP 401"), ([reply("{}")] * 2, "expected form"),
    ([httpx.Response(200, text="<html>")] * 2, "expected form"), ([reply('{"val', "length")], "cut short"),
])
def test_failures_end_in_one_safe_error(responses, message):
    provider, sent, _ = groq(*responses)
    with pytest.raises(LLMError, match=message) as error:
        provider.complete("s", "document text", Out)
    assert len(sent) == len(responses)
    assert "secret" not in str(error.value) and "document text" not in str(error.value)


@pytest.mark.parametrize("schema", [SlipPage, StatementPage, NoteAnswer])
def test_schemas_meet_strict_mode(schema):
    """Groq needs every property required and no extra ones, at every level."""
    full = schema.model_json_schema()
    for part in (full, *full.get("$defs", {}).values()):
        assert part["additionalProperties"] is False and set(part["required"]) == set(part["properties"])


# Gemini

def told(text, finish="STOP", **usage):
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "thinking", "thought": True}, {"text": text}]}, "finishReason": finish}], "usageMetadata": usage})


def limited(quota="GenerateRequestsPerMinutePerProject", delay="31s"):
    return httpx.Response(429, json={"error": {"code": 429, "details": [{"violations": [{"quotaId": quota}]}, {"retryDelay": delay}]}})


def test_gemini_gets_the_same_schema_and_its_key_stays_out_of_the_address():
    provider, sent, _ = provider_with(GeminiProvider, told(GOOD, promptTokenCount=7, candidatesTokenCount=2, thoughtsTokenCount=3))
    assert provider.complete("rules", "text", Out) == Out(value=1)
    body = json.loads(sent[0].content)
    assert sent[0].headers["x-goog-api-key"] == "secret" and "secret" not in str(sent[0].url) + str(body)
    assert body["systemInstruction"]["parts"][0]["text"] == "rules" and body["contents"][0]["parts"][0]["text"] == "text"
    assert body["generationConfig"]["responseJsonSchema"] == Out.model_json_schema() and "tools" not in body
    assert (provider.last.provider, provider.last.prompt_tokens, provider.last.completion_tokens) == ("gemini", 7, 5)


@pytest.mark.parametrize("responses, kind, message", [
    ([limited("GenerateRequestsPerDayPerProject")], LLMUnavailable, "usage limit"), ([limited(delay="90s")], LLMUnavailable, "usage limit"),
    ([httpx.Response(503)] * 3, LLMUnavailable, "HTTP 503"), ([httpx.ReadTimeout("slow")] * 3, LLMUnavailable, "could not be reached"),
    ([httpx.Response(400, text="API_KEY_INVALID secret")], LLMUnavailable, "HTTP 400"), ([httpx.Response(400, text="bad schema")], LLMError, "HTTP 400"),
    ([told('{"val', "MAX_TOKENS")], LLMError, "cut short"), ([told("{}")] * 2, LLMError, "expected form"),
    ([httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}})] * 2, LLMError, "expected form"),
])
def test_gemini_failures(responses, kind, message):
    provider, sent, _ = provider_with(GeminiProvider, *responses)
    with pytest.raises(LLMError, match=message) as error:
        provider.complete("s", "document text", Out)
    assert type(error.value) is kind and len(sent) == len(responses) and "secret" not in str(error.value)


def test_a_short_limit_is_waited_for():
    provider, _, slept = provider_with(GeminiProvider, limited(), told(GOOD))
    assert provider.complete("s", "c", Out).value == 1 and slept == [31]


# Switching

class Chain:
    """Groq then Gemini with scripted replies, and a clock that only moves when told."""

    def __init__(self, first, second):
        self.now, self.switched, self.waits = 0.0, [], []
        self.groq, self.to_groq, _ = provider_with(GroqProvider, *first, quick=True)
        self.gemini, self.to_gemini, _ = provider_with(GeminiProvider, *second, quick=True)
        self.llm = FallbackProvider([self.groq, self.gemini], {}, self.sleep, lambda: self.now)
        self.llm.on_switch = self.switched.append

    def sleep(self, seconds):
        self.waits.append(seconds)
        self.now += seconds

    def ask(self):
        return self.llm.complete("s", "c", Out).value

    def asked(self):
        return len(self.to_groq), len(self.to_gemini)


TOO_MANY = httpx.Response(429, headers={"retry-after": "600"})


def test_the_first_provider_is_used_alone_while_it_works():
    chain = Chain([reply(GOOD)], [])
    assert chain.ask() == 1 and chain.asked() == (1, 0) and not chain.switched
    assert (chain.llm.last.provider, chain.llm.last.fallback_reason) == ("groq", None)


@pytest.mark.parametrize("failures, reason", [
    ([TOO_MANY], "usage limit reached"), ([httpx.Response(429)] * 2, "usage limit reached"), ([httpx.Response(503)] * 2, "service failing"),
    ([httpx.ReadTimeout("slow")] * 2, "no answer in time"), ([httpx.ConnectError("down")] * 2, "could not be reached"), ([httpx.Response(401)], "request refused"),
])
def test_it_switches_when_the_first_provider_is_not_available(failures, reason):
    chain = Chain(failures, [told(GOOD)])
    assert chain.ask() == 1 and chain.asked() == (len(failures), 1) and chain.switched == ["gemini-m"]
    assert (chain.llm.last.provider, chain.llm.last.model, chain.llm.last.fallback_reason) == ("gemini", "gemini-m", reason)


def test_a_provider_that_failed_rests_and_is_then_asked_again():
    chain = Chain([TOO_MANY, reply(GOOD)], [told(GOOD), told(GOOD)])
    chain.ask(), chain.ask()
    assert chain.asked() == (1, 2)  # not asked a second time while resting
    chain.now = 601
    chain.ask()
    assert chain.asked() == (2, 2) and chain.llm.last == Call(provider="groq", model="groq-m", seconds=chain.llm.last.seconds, prompt_tokens=0, completion_tokens=0)


@pytest.mark.parametrize("bad", [[reply("{}")] * 2, [reply('{"val', "length")], [httpx.Response(400)]])
def test_a_bad_answer_is_not_a_reason_to_switch(bad):
    """Shopping for an answer that passes the checks would weaken them."""
    chain = Chain(bad, [])
    with pytest.raises(LLMError) as error:
        chain.ask()
    assert not isinstance(error.value, LLMUnavailable) and chain.asked() == (len(bad), 0)


def test_when_both_fail_it_says_why_and_ends():
    chain = Chain([TOO_MANY], [limited("GenerateRequestsPerDayPerProject")])
    for _ in range(2):  # the second time nobody is asked
        with pytest.raises(LLMUnavailable, match=r"Groq: usage limit reached, Gemini: usage limit reached") as error:
            chain.ask()
    assert chain.asked() == (1, 1) and chain.waits == [] and error.value.retry_after == 600


def test_refused_keys_fail_at_once():
    chain = Chain([httpx.Response(401)], [httpx.Response(403)])
    with pytest.raises(LLMUnavailable, match="request refused"):
        chain.ask()
    assert chain.waits == []


def test_when_both_rest_briefly_it_waits_once():
    chain = Chain([httpx.Response(429, headers={"retry-after": "20"}), reply(GOOD)], [limited()])
    assert chain.ask() == 1 and chain.waits == [20] and chain.llm.last.fallback_reason is None
    chain = Chain([httpx.Response(429, headers={"retry-after": "20"})] * 2, [limited()] * 2)
    with pytest.raises(LLMUnavailable):
        chain.ask()
    assert chain.waits == [20]


def test_provider_selection():
    def chosen(**values):
        return get_provider(Settings(_env_file=None, **values))
    alone = chosen(groq_api_key="k")
    assert isinstance(alone, GroqProvider) and alone.model == "openai/gpt-oss-120b"
    both = chosen(groq_api_key="k", gemini_api_key="k")
    assert [p.name for p in both.providers] == ["groq", "gemini"] and both.model == "openai/gpt-oss-120b"
    assert [p.name for p in chosen(llm_provider="gemini", llm_fallback="groq", groq_api_key="k", gemini_api_key="k").providers] == ["gemini", "groq"]
    assert isinstance(chosen(llm_provider="gemini", gemini_api_key="k"), GeminiProvider)
    assert isinstance(chosen(llm_fallback="none", groq_api_key="k", gemini_api_key="k"), GroqProvider)
    for name in ("groq", "gemini"):
        with pytest.raises(LLMError, match=f"{name.upper()}_API_KEY"):
            chosen(llm_provider=name)
