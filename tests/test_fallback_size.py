"""The fallback is skipped, with a logged reason, when the prompt can't fit its request limit."""

import json
import logging

import pytest

from model import adapter
from model.adapter import ProviderError
from model.providers.groq import GroqProvider

SCHEMA = {"type": "object"}


class Stub:
    def __init__(self, name, limit=None, exc=None):
        self.name, self.model, self.exc, self.calls = name, "m", exc, 0
        if limit:
            self.max_request_tokens = limit

    def complete(self, prompt, schema):
        self.calls += 1
        if self.exc:
            raise self.exc
        return {}, 1, 1


def use(monkeypatch, fallback):
    primary = Stub("gemini", exc=ProviderError("gemini returned HTTP 429"))
    monkeypatch.setattr(adapter, "get_provider", lambda: primary)
    monkeypatch.setattr(adapter, "get_fallback_provider", lambda: fallback)


def test_too_large_prompt_skips_the_fallback_and_says_why(monkeypatch, caplog):
    monkeypatch.delenv("FALLBACK_MAX_REQUEST_TOKENS", raising=False)
    fallback = Stub("groq", limit=8000)
    use(monkeypatch, fallback)
    with caplog.at_level(logging.WARNING, logger="model.adapter"):
        with pytest.raises(ProviderError) as e:
            adapter.complete_structured("x" * 30_000, SCHEMA)
    assert fallback.calls == 0
    assert "429" in str(e.value) and "skipped" in str(e.value) and "8000" in str(e.value)
    events = [json.loads(r.getMessage()) for r in caplog.records]
    skip = next(x for x in events if x["event"] == "model_fallback_skipped")
    assert skip["reason"] == "prompt_too_large" and skip["limit_tokens"] == 8000


def test_small_prompt_still_uses_the_fallback(monkeypatch):
    fallback = Stub("groq", limit=8000)
    use(monkeypatch, fallback)
    _, usage = adapter.complete_structured("short", SCHEMA)
    assert fallback.calls == 1 and usage.fallback_used


def test_limit_can_be_set_from_env(monkeypatch):
    monkeypatch.setenv("FALLBACK_MAX_REQUEST_TOKENS", "100000")
    fallback = Stub("groq", limit=8000)
    use(monkeypatch, fallback)
    adapter.complete_structured("x" * 30_000, SCHEMA)
    assert fallback.calls == 1


def test_groq_declares_a_limit():
    assert GroqProvider("m", "k").max_request_tokens == 8000
