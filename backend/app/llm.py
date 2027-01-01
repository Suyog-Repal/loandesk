"""One interface for language models. Callers never see which provider is behind it."""

import time
from typing import Protocol

import httpx
from pydantic import BaseModel, ValidationError

from app.config import Settings


class LLMError(Exception):
    """The model gave no usable answer. The message is safe to show and holds no document text."""


class LLMUnavailable(LLMError):
    """The provider cannot be used right now. Nothing is wrong with the document."""


class LLMProvider(Protocol):
    name: str
    model: str

    def complete[T: BaseModel](self, system: str, content: str, schema: type[T]) -> T: ...


class GroqProvider:
    name = "groq"
    URL = "https://api.groq.com/openai/v1/chat/completions"
    RETRIES, TIMEOUT = 2, 60
    LIMIT_RETRIES, LONGEST_WAIT = 5, 70  # the free tier's token limit refills within a minute
    MAX_TOKENS = 5000  # the free tier allows 8,000 tokens a minute, prompt included

    def __init__(self, api_key: str, model: str, client: httpx.Client | None = None, sleep=time.sleep):
        self.model = model
        self._client = client or httpx.Client(timeout=self.TIMEOUT)
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._sleep = sleep

    def complete[T: BaseModel](self, system: str, content: str, schema: type[T]) -> T:
        body = {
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
        for _ in range(2):  # one more try if the answer does not fit the schema
            text = self._send(body)
            try:
                return schema.model_validate_json(text)
            except ValidationError:
                continue
        raise LLMError("The model's answer did not have the expected form.")

    def _send(self, body: dict) -> str:
        for attempt in range(self.LIMIT_RETRIES + 1):
            wait, reason, allowed = 2.0 ** attempt, "The model could not be reached.", self.RETRIES
            try:
                response = self._client.post(self.URL, json=body, headers=self._headers)
            except httpx.TransportError:
                pass
            else:
                status = response.status_code
                if status == 200:
                    return self._text(response)
                if status == 400 and "json_validate_failed" in response.text:
                    return ""  # counts as an invalid answer
                if status != 429 and status < 500:
                    # 400, 413 and 422 are about this request. Others, such as a bad key, affect every request.
                    kind = LLMError if status in (400, 413, 422) else LLMUnavailable
                    raise kind(f"The model provider refused the request (HTTP {status}).")
                reason = "The model's usage limit is reached." if status == 429 else f"The model provider failed (HTTP {status})."
                allowed = self.LIMIT_RETRIES if status == 429 else self.RETRIES
                try:
                    wait = float(response.headers["retry-after"])
                except (KeyError, ValueError):
                    pass
            if attempt >= allowed or wait > self.LONGEST_WAIT:
                break
            self._sleep(wait)
        raise LLMUnavailable(reason)

    @staticmethod
    def _text(response: httpx.Response) -> str:
        try:
            choice = response.json()["choices"][0]
            text, finish = choice["message"]["content"], choice["finish_reason"]
        except (ValueError, KeyError, IndexError, TypeError):
            return ""
        if finish == "length":
            raise LLMError("The model's answer was cut short.")
        return text or ""


def get_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider != "groq":
        raise LLMError(f"The {settings.llm_provider} provider is not available yet. Set LLM_PROVIDER=groq.")
    if not settings.groq_api_key:
        raise LLMError("GROQ_API_KEY is not set.")
    return GroqProvider(settings.groq_api_key.get_secret_value(), settings.groq_model)
