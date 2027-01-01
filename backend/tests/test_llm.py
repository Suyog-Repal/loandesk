import json

import httpx
import pytest
from pydantic import BaseModel

from app.config import Settings
from app.extraction import SlipPage, StatementPage
from app.llm import GroqProvider, LLMError, get_provider
from app.notes import NoteAnswer


class Out(BaseModel):
    value: int


def reply(content, finish="stop"):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}, "finish_reason": finish}]})


def groq(*responses):
    sent, waits, queue = [], [], list(responses)

    def handle(request):
        sent.append(request)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    provider = GroqProvider("secret", "m", httpx.Client(transport=httpx.MockTransport(handle)), waits.append)
    return provider, sent, waits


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


def test_provider_selection():
    def chosen(**values):
        return get_provider(Settings(_env_file=None, **values))
    assert chosen(llm_provider="groq", groq_api_key="k").model == "openai/gpt-oss-120b"
    with pytest.raises(LLMError, match="GROQ_API_KEY"):
        chosen(llm_provider="groq", groq_api_key=None)
    with pytest.raises(LLMError, match="gemini"):
        chosen(llm_provider="gemini", gemini_api_key="k")
