"""One interface for language models. Callers never see which provider is behind it."""

import time
from collections.abc import Callable, Sequence
from typing import Protocol

import httpx
from pydantic import BaseModel, ValidationError

from app.config import Settings


class LLMError(Exception):
    """The model gave no usable answer. The message is safe to show and holds no document text."""


class LLMUnavailable(LLMError):
    """The provider cannot be used right now. Nothing is wrong with the document."""

    def __init__(self, message: str, reason: str = "not available", retry_after: float | None = None):
        super().__init__(message)
        self.reason, self.retry_after = reason, retry_after


class Call(BaseModel):
    """Who answered, and what it took. Seconds and tokens include that provider's own retries."""
    provider: str
    model: str
    seconds: float
    prompt_tokens: int
    completion_tokens: int
    fallback_reason: str | None = None  # why the first provider did not answer


class LLMProvider(Protocol):
    name: str
    model: str
    last: Call | None  # about the latest answer, usable or not

    def complete[T: BaseModel](self, system: str, content: str, schema: type[T]) -> T: ...


class HttpProvider:
    """Retries, limits and validation, the same for every provider. Subclasses only translate."""
    name: str
    RETRIES, TIMEOUT = 2, 60
    LIMIT_RETRIES, LONGEST_WAIT = 5, 70  # the free tiers' limits per minute refill within a minute

    def __init__(self, api_key: str, model: str, client: httpx.Client | None = None, sleep=time.sleep, *, quick: bool = False):
        """quick gives up sooner, for when another provider can take over."""
        if quick:
            self.RETRIES, self.TIMEOUT, self.LIMIT_RETRIES, self.LONGEST_WAIT = 1, 30, 1, 5
        self.model, self.last = model, None
        self._client = client or httpx.Client(timeout=self.TIMEOUT)
        self._headers = self._auth(api_key)
        self._sleep = sleep

    def complete[T: BaseModel](self, system: str, content: str, schema: type[T]) -> T:
        body, began = self._body(system, content, schema), time.monotonic()
        self.last, self._tokens = None, [0, 0]
        try:
            for _ in range(2):  # one more try if the answer does not fit the schema
                text = self._send(body)
                try:
                    return schema.model_validate_json(text)
                except ValidationError:
                    continue
            raise LLMError("The model's answer did not have the expected form.")
        finally:
            self.last = Call(
                provider=self.name, model=self.model, seconds=round(time.monotonic() - began, 2),
                prompt_tokens=self._tokens[0], completion_tokens=self._tokens[1])

    def _send(self, body: dict) -> str:
        for attempt in range(self.LIMIT_RETRIES + 1):
            wait, retry_after, allowed = 2.0 ** attempt, None, self.RETRIES
            try:
                response = self._client.post(self._url(), json=body, headers=self._headers)
            except httpx.TransportError as error:
                message, reason = "The model could not be reached.", "no answer in time" if isinstance(error, httpx.TimeoutException) else "could not be reached"
            else:
                status = response.status_code
                if status == 200:
                    return self._read(response)
                if self._is_invalid_answer(response):
                    return ""
                if status != 429 and status < 500:
                    message = f"The model provider refused the request (HTTP {status})."
                    # 400, 413 and 422 are about this request. Others, such as a bad key, affect every request.
                    if status in (400, 413, 422) and not self._is_bad_key(response):
                        raise LLMError(message)
                    raise LLMUnavailable(message, "request refused", 600)  # a minute will not mend a key
                if status == 429:
                    message, reason, allowed = "The model's usage limit is reached.", "usage limit reached", self.LIMIT_RETRIES
                else:
                    message, reason = f"The model provider failed (HTTP {status}).", "service failing"
                retry_after = self._retry_after(response)
                wait = wait if retry_after is None else retry_after
            if attempt >= allowed or wait > self.LONGEST_WAIT:
                break
            self._sleep(wait)
        raise LLMUnavailable(message, reason, retry_after)

    def _read(self, response: httpx.Response) -> str:
        """An unreadable reply becomes empty text, which counts as an invalid answer."""
        try:
            reply = response.json()
            for i, count in enumerate(self.usage(reply)):
                self._tokens[i] += count
            text, cut_short = self._text(reply)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            return ""
        if cut_short:
            raise LLMError("The model's answer was cut short.")
        return text or ""

    def _retry_after(self, response: httpx.Response) -> float | None:
        try:
            return float(response.headers["retry-after"])
        except (KeyError, ValueError):
            return None

    def _is_invalid_answer(self, response: httpx.Response) -> bool:
        return False

    def _is_bad_key(self, response: httpx.Response) -> bool:
        return False


class GroqProvider(HttpProvider):
    name = "groq"
    MAX_TOKENS = 5000  # the free tier allows 8,000 tokens a minute, prompt included

    def _url(self) -> str:
        return "https://api.groq.com/openai/v1/chat/completions"

    def _auth(self, key: str) -> dict:
        return {"Authorization": f"Bearer {key}"}

    def _body(self, system: str, content: str, schema: type[BaseModel]) -> dict:
        return {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
            "temperature": 0,
            "max_completion_tokens": self.MAX_TOKENS,
            "reasoning_effort": "low",
            "include_reasoning": False,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": schema.__name__, "strict": True, "schema": schema.model_json_schema()},
            },
        }

    def _is_invalid_answer(self, response: httpx.Response) -> bool:
        return response.status_code == 400 and "json_validate_failed" in response.text

    @staticmethod
    def usage(reply: dict) -> tuple[int, int]:
        used = reply.get("usage") or {}
        return used.get("prompt_tokens", 0), used.get("completion_tokens", 0)

    @staticmethod
    def _text(reply: dict) -> tuple[str | None, bool]:
        choice = reply["choices"][0]
        return choice["message"]["content"], choice["finish_reason"] == "length"


class GeminiProvider(HttpProvider):
    name = "gemini"
    MAX_TOKENS = 8000

    def _url(self) -> str:
        return f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"

    def _auth(self, key: str) -> dict:
        return {"x-goog-api-key": key}  # never in the address, which ends up in logs

    def _body(self, system: str, content: str, schema: type[BaseModel]) -> dict:
        return {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": content}]}],
            "generationConfig": {
                "temperature": 0,
                "maxOutputTokens": self.MAX_TOKENS,
                "thinkingConfig": {"thinkingLevel": "low"},
                "responseMimeType": "application/json",
                "responseJsonSchema": schema.model_json_schema(),
            },
        }

    def _is_bad_key(self, response: httpx.Response) -> bool:
        return "API_KEY_INVALID" in response.text  # sent as HTTP 400

    def _retry_after(self, response: httpx.Response) -> float | None:
        if "PerDay" in response.text:
            return 3600.0  # the delay Gemini suggests is too short for its daily limit
        try:
            return next(float(d["retryDelay"].rstrip("s")) for d in response.json()["error"]["details"] if "retryDelay" in d)
        except (ValueError, KeyError, TypeError, AttributeError, StopIteration):
            return super()._retry_after(response)

    @staticmethod
    def usage(reply: dict) -> tuple[int, int]:
        used = reply.get("usageMetadata") or {}
        return used.get("promptTokenCount", 0), used.get("candidatesTokenCount", 0) + used.get("thoughtsTokenCount", 0)

    @staticmethod
    def _text(reply: dict) -> tuple[str | None, bool]:
        answer = reply["candidates"][0]
        if answer.get("finishReason") == "MAX_TOKENS":
            return None, True
        return "".join(p.get("text", "") for p in answer["content"]["parts"] if not p.get("thought")), False


class FallbackProvider:
    """Asks the first provider, and the next one when it is not available. One that failed is left alone for a while."""
    COOLDOWN = 60  # when the provider does not say how long
    LONGEST_WAIT = 70

    def __init__(self, providers: Sequence[LLMProvider], cooling: dict[str, tuple[float, str]], sleep=time.sleep, clock=time.monotonic):
        """cooling holds, for each model, when it may be asked again and why it may not be asked now."""
        self.providers, self.name, self.model, self.last = providers, providers[0].name, providers[0].model, None
        self.on_switch: Callable[[str], None] = lambda model: None
        self._cooling, self._sleep, self._clock = cooling, sleep, clock

    def complete[T: BaseModel](self, system: str, content: str, schema: type[T]) -> T:
        self.last = None
        for final in (False, True):  # if all are resting and one is back within a minute, wait for it once
            for provider in self.providers:
                until, _ = self._cooling.get(provider.model, (0.0, ""))
                if self._clock() < until:
                    continue
                first = provider is self.providers[0]
                if not first:
                    self.on_switch(provider.model)
                try:
                    return provider.complete(system, content, schema)
                except LLMUnavailable as error:
                    rest = self.COOLDOWN if error.retry_after is None else error.retry_after
                    self._cooling[provider.model] = self._clock() + rest, error.reason
                finally:
                    if provider.last:
                        reason = None if first else self._cooling[self.providers[0].model][1]
                        self.last = provider.last.model_copy(update={"fallback_reason": reason})
            wait = max(0.0, min(self._cooling[p.model][0] for p in self.providers) - self._clock())
            if final or wait > self.LONGEST_WAIT:
                break
            self._sleep(wait)
        causes = ", ".join(f"{p.name.title()}: {self._cooling[p.model][1]}" for p in self.providers)
        raise LLMUnavailable(f"No language model is available right now ({causes}).", "all providers unavailable", wait)


PROVIDERS = {"groq": GroqProvider, "gemini": GeminiProvider}
# shortcut: kept in this process's memory. There is one process, and after a restart one failed call fills it again.
_cooling: dict[str, tuple[float, str]] = {}


def get_provider(settings: Settings) -> LLMProvider:
    def make(name: str, quick: bool) -> HttpProvider:
        return PROVIDERS[name](getattr(settings, f"{name}_api_key").get_secret_value(), getattr(settings, f"{name}_model"), quick=quick)

    first, second = settings.llm_provider, settings.llm_fallback
    if not getattr(settings, f"{first}_api_key"):
        raise LLMError(f"{first.upper()}_API_KEY is not set.")
    if second in ("none", first) or not getattr(settings, f"{second}_api_key"):
        return make(first, quick=False)
    return FallbackProvider([make(first, quick=True), make(second, quick=True)], _cooling)
