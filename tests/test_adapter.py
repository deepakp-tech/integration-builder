import json
import logging
import os

import httpx
import pytest

from model import adapter
from model.adapter import (
    ProviderError,
    SecretInPromptError,
    Usage,
    complete_structured,
)
from model.providers.fake import FakeProvider, RecordingNotFound, prompt_hash

TOY_SCHEMA = {
    "type": "object",
    "properties": {"name": {"type": "string"}, "count": {"type": "integer"}},
    "required": ["name", "count"],
    "additionalProperties": False,
}

ENV_KEYS = [
    "MODEL_PROVIDER",
    "MODEL_NAME",
    "FALLBACK_PROVIDER",
    "FALLBACK_MODEL_NAME",
    "MODEL_PRICE_IN_PER_MTOK",
    "MODEL_PRICE_OUT_PER_MTOK",
    "FAKE_RECORDINGS_DIR",
]


@pytest.fixture
def env(monkeypatch, tmp_path):
    for k in ENV_KEYS:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("MODEL_PROVIDER", "fake")
    monkeypatch.setenv("MODEL_NAME", "fake-1")
    monkeypatch.setenv("FAKE_RECORDINGS_DIR", str(tmp_path))
    return tmp_path


def record(dir_, prompt, schema, response, in_tok=100, out_tok=20):
    FakeProvider(dir_).save(prompt, schema, response, in_tok, out_tok)


# --- criterion 2: interface, env selection, logging, cost --------------------


def test_complete_structured_returns_obj_and_usage(env):
    record(env, "hello", TOY_SCHEMA, {"name": "a", "count": 1})
    obj, usage = complete_structured("hello", TOY_SCHEMA)
    assert obj == {"name": "a", "count": 1}
    assert isinstance(usage, Usage)
    assert (usage.provider, usage.model) == ("fake", "fake-1")
    assert (usage.input_tokens, usage.output_tokens) == (100, 20)
    assert usage.cost_usd == 0
    assert usage.fallback_used is False


def test_provider_and_model_from_env(env, monkeypatch):
    monkeypatch.setenv("MODEL_PROVIDER", "gemini")
    monkeypatch.setenv("MODEL_NAME", "some-flash")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    p = adapter.get_provider()
    assert (p.name, p.model) == ("gemini", "some-flash")
    monkeypatch.setenv("MODEL_PROVIDER", "groq")
    monkeypatch.setenv("MODEL_NAME", "openai/gpt-oss-120b")
    monkeypatch.setenv("GROQ_API_KEY", "k")
    p = adapter.get_provider()
    assert (p.name, p.model) == ("groq", "openai/gpt-oss-120b")


@pytest.mark.parametrize("provider,key", [("gemini", "GEMINI_API_KEY"), ("groq", "GROQ_API_KEY")])
def test_timeout_read_from_env(env, monkeypatch, provider, key):
    monkeypatch.setenv("MODEL_PROVIDER", provider)
    monkeypatch.setenv(key, "k")
    monkeypatch.delenv("MODEL_TIMEOUT_SECONDS", raising=False)
    assert adapter.get_provider().timeout == 90
    monkeypatch.setenv("MODEL_TIMEOUT_SECONDS", "12.5")
    assert adapter.get_provider().timeout == 12.5


@pytest.mark.parametrize("bad", ["0", "-1", "abc"])
def test_invalid_timeout_rejected(env, monkeypatch, bad):
    monkeypatch.setenv("MODEL_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("MODEL_TIMEOUT_SECONDS", bad)
    with pytest.raises(ValueError):
        adapter.get_provider()


def test_unknown_provider_rejected(env, monkeypatch):
    monkeypatch.setenv("MODEL_PROVIDER", "nope")
    with pytest.raises(ValueError):
        adapter.get_provider()


def test_anthropic_is_config_slot_only(env, monkeypatch):
    monkeypatch.setenv("MODEL_PROVIDER", "anthropic")
    with pytest.raises(NotImplementedError):
        adapter.get_provider()


def test_missing_api_key_raises(env, monkeypatch):
    monkeypatch.setenv("MODEL_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ProviderError):
        adapter.get_provider()


def _log_records(caplog):
    return [json.loads(r.getMessage()) for r in caplog.records if r.name == "model.adapter"]


def test_every_call_logs_tokens_and_cost(env, caplog):
    record(env, "hello", TOY_SCHEMA, {"name": "a", "count": 1})
    with caplog.at_level(logging.INFO, logger="model.adapter"):
        complete_structured("hello", TOY_SCHEMA)
    recs = [r for r in _log_records(caplog) if r["event"] == "model_call"]
    assert len(recs) == 1
    r = recs[0]
    assert r["input_tokens"] == 100 and r["output_tokens"] == 20
    assert r["cost_usd"] == 0
    assert r["provider"] == "fake" and r["model"] == "fake-1"
    assert "hello" not in json.dumps(r)  # prompt text is never logged


def test_cost_computed_from_env_prices(env, monkeypatch):
    monkeypatch.setenv("MODEL_PRICE_IN_PER_MTOK", "2")
    monkeypatch.setenv("MODEL_PRICE_OUT_PER_MTOK", "10")
    record(env, "p", TOY_SCHEMA, {"name": "a", "count": 1}, in_tok=1_000_000, out_tok=500_000)
    _, usage = complete_structured("p", TOY_SCHEMA)
    assert usage.cost_usd == pytest.approx(2 + 5)


def test_schema_invalid_output_raises_without_fallback(env):
    record(env, "bad", TOY_SCHEMA, {"name": "a"})
    with pytest.raises(adapter.SchemaInvalidOutput):
        complete_structured("bad", TOY_SCHEMA)


# --- fallback -----------------------------------------------------------------


class _Stub:
    def __init__(self, name, model, result=None, exc=None):
        self.name, self.model, self.result, self.exc, self.calls = name, model, result, exc, 0

    def complete(self, prompt, json_schema):
        self.calls += 1
        if self.exc:
            raise self.exc
        return self.result, 10, 5


@pytest.mark.parametrize(
    "primary",
    [
        _Stub("gemini", "g", exc=ProviderError("503")),
        _Stub("gemini", "g", result={"name": "x"}),  # schema-invalid
    ],
)
def test_fallback_used_once_and_logged(env, monkeypatch, caplog, primary):
    fallback = _Stub("groq", "openai/gpt-oss-120b", result={"name": "ok", "count": 2})
    monkeypatch.setattr(adapter, "get_provider", lambda: primary)
    monkeypatch.setattr(adapter, "get_fallback_provider", lambda: fallback)
    with caplog.at_level(logging.INFO, logger="model.adapter"):
        obj, usage = complete_structured("q", TOY_SCHEMA)
    assert obj == {"name": "ok", "count": 2}
    assert primary.calls == 1 and fallback.calls == 1
    assert usage.provider == "groq" and usage.fallback_used is True
    events = [r["event"] for r in _log_records(caplog)]
    assert "model_fallback" in events


def test_fallback_failure_propagates(env, monkeypatch):
    primary = _Stub("gemini", "g", exc=ProviderError("503"))
    fallback = _Stub("groq", "x", exc=ProviderError("500"))
    monkeypatch.setattr(adapter, "get_provider", lambda: primary)
    monkeypatch.setattr(adapter, "get_fallback_provider", lambda: fallback)
    with pytest.raises(ProviderError):
        complete_structured("q", TOY_SCHEMA)
    assert fallback.calls == 1


def test_no_fallback_configured_returns_none(env):
    assert adapter.get_fallback_provider() is None


# --- criterion 3: fake replay and secret guard -------------------------------


def test_fake_replays_by_prompt_hash(env):
    record(env, "one", TOY_SCHEMA, {"name": "one", "count": 1})
    record(env, "two", TOY_SCHEMA, {"name": "two", "count": 2})
    assert complete_structured("two", TOY_SCHEMA)[0]["name"] == "two"
    assert complete_structured("one", TOY_SCHEMA)[0]["name"] == "one"
    assert (env / f"{prompt_hash('one', TOY_SCHEMA)}.json").exists()


def test_prompt_hash_depends_on_prompt_and_schema():
    assert prompt_hash("a", TOY_SCHEMA) != prompt_hash("b", TOY_SCHEMA)
    assert prompt_hash("a", TOY_SCHEMA) != prompt_hash("a", {"type": "object"})
    assert prompt_hash("a", TOY_SCHEMA) == prompt_hash("a", dict(reversed(TOY_SCHEMA.items())))


def test_fake_missing_recording_raises(env):
    with pytest.raises(RecordingNotFound):
        complete_structured("never recorded", TOY_SCHEMA)


@pytest.mark.parametrize(
    "prompt",
    [
        "use Bearer abc123def",
        "header bearer eyJhbGciOi.x.y",
        "Authorization: Token xyz",
        "authorization:xyz",
        'headers = {"AUTHORIZATION": "x"}',
    ],
)
def test_adapter_refuses_secret_prompts(env, monkeypatch, prompt):
    called = []
    monkeypatch.setattr(adapter, "get_provider", lambda: called.append(1))
    with pytest.raises(SecretInPromptError):
        complete_structured(prompt, TOY_SCHEMA)
    assert called == []


def test_word_bearer_alone_is_allowed(env):
    # The spec may say "auth type: bearer" without carrying a token.
    record(env, "auth type is bearer.", TOY_SCHEMA, {"name": "a", "count": 1})
    complete_structured("auth type is bearer.", TOY_SCHEMA)


# --- criterion 4: live smoke test (not part of Done-when) -------------------


@pytest.mark.live
def test_gemini_live_smoke(monkeypatch):
    if not os.environ.get("GEMINI_API_KEY"):
        pytest.skip("GEMINI_API_KEY not set")
    monkeypatch.setenv("MODEL_PROVIDER", "gemini")
    monkeypatch.delenv("FALLBACK_PROVIDER", raising=False)
    obj, usage = complete_structured(
        "Return a JSON object for a fruit called 'apple' with count 3.", TOY_SCHEMA
    )
    assert set(obj) == {"name", "count"}
    assert isinstance(obj["count"], int)
    assert usage.provider == "gemini" and usage.input_tokens > 0


@pytest.mark.live
def test_groq_live_fallback(monkeypatch, caplog):
    if not os.environ.get("GROQ_API_KEY"):
        pytest.skip("GROQ_API_KEY not set")
    monkeypatch.setenv("FALLBACK_PROVIDER", "groq")
    monkeypatch.setenv(
        "FALLBACK_MODEL_NAME", os.environ.get("FALLBACK_MODEL_NAME") or "openai/gpt-oss-120b"
    )
    primary = _Stub("gemini", "forced-failure", exc=ProviderError("forced"))
    monkeypatch.setattr(adapter, "get_provider", lambda: primary)
    with caplog.at_level(logging.INFO, logger="model.adapter"):
        obj, usage = complete_structured(
            "Return a JSON object for a fruit called 'apple' with count 3.", TOY_SCHEMA
        )
    assert set(obj) == {"name", "count"}
    assert usage.provider == "groq" and usage.fallback_used is True
    assert usage.input_tokens > 0
    assert "model_fallback" in [r["event"] for r in _log_records(caplog)]


def test_gemini_sends_schema_with_defs_and_refs_intact(monkeypatch):
    from model.providers import gemini

    schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {"a": {"$ref": "#/$defs/x"}},
        "$defs": {"x": {"type": "string"}},
    }
    sent = {}

    def post(url, **kwargs):
        sent.update(kwargs["json"])
        body = {"candidates": [{"content": {"parts": [{"text": '{"a": "b"}'}]}}]}
        return httpx.Response(200, json=body)

    monkeypatch.setattr(gemini.httpx, "post", post)
    obj, _, _ = gemini.GeminiProvider("m", "k").complete("p", schema)
    assert obj == {"a": "b"}
    config = sent["generationConfig"]
    assert config["responseJsonSchema"] == schema
    assert "responseSchema" not in config
    assert config["responseMimeType"] == "application/json"


@pytest.mark.parametrize(
    "body,expected",
    [
        (
            {
                "candidates": [{"finishReason": "MAX_TOKENS", "content": {}}],
                "usageMetadata": {"thoughtsTokenCount": 65000},
            },
            "finishReason=MAX_TOKENS, thoughtsTokenCount=65000",
        ),
        ({"promptFeedback": {"blockReason": "SAFETY"}}, "blockReason=SAFETY"),
        (
            {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "secret{"}]}}]},
            "finishReason=STOP",
        ),
    ],
)
def test_gemini_error_names_the_finish_reason(monkeypatch, body, expected):
    from model.providers import gemini

    monkeypatch.setattr(gemini.httpx, "post", lambda url, **kw: httpx.Response(200, json=body))
    with pytest.raises(ProviderError, match=expected) as e:
        gemini.GeminiProvider("m", "k").complete("p", TOY_SCHEMA)
    assert "secret" not in str(e.value)


def test_gemini_bounds_output_and_logs_finish_reason(monkeypatch, caplog):
    from model.providers import gemini

    sent = {}

    def post(url, **kwargs):
        sent.update(kwargs["json"]["generationConfig"])
        candidate = {"finishReason": "STOP", "content": {"parts": [{"text": "{}"}]}}
        return httpx.Response(200, json={"candidates": [candidate]})

    monkeypatch.setattr(gemini.httpx, "post", post)
    with caplog.at_level(logging.INFO, logger="model.adapter.gemini"):
        gemini.GeminiProvider("m", "k").complete("p", TOY_SCHEMA)
    assert sent["maxOutputTokens"] == 8192
    assert "thinkingConfig" not in sent
    assert "finishReason=STOP" in caplog.text


def test_gemini_400_reports_only_the_error_message(monkeypatch, caplog):
    from model.providers import gemini

    body = {"error": {"message": "Bad field x for key SEKRIT", "details": ["do-not-log"]}}
    monkeypatch.setattr(gemini.httpx, "post", lambda url, **kw: httpx.Response(400, json=body))
    with pytest.raises(ProviderError, match="HTTP 400: Bad field x") as e:
        gemini.GeminiProvider("m", "SEKRIT").complete("p", TOY_SCHEMA)
    for text in (str(e.value), caplog.text):
        assert "SEKRIT" not in text and "do-not-log" not in text
    assert "Bad field x" in caplog.text


def test_gemini_3_omits_temperature(monkeypatch):
    from model.providers import gemini

    sent = {}

    def post(url, **kwargs):
        sent.update(kwargs["json"]["generationConfig"])
        candidate = {
            "finishReason": "STOP",
            "content": {"parts": [{"text": '{"name": "a", "count": 1}'}]},
        }
        return httpx.Response(200, json={"candidates": [candidate]})

    monkeypatch.setattr(gemini.httpx, "post", post)
    gemini.GeminiProvider("gemini-3.5-flash-lite", "k").complete("p", TOY_SCHEMA)
    assert "temperature" not in sent
    assert sent["thinkingConfig"] == {"thinkingLevel": "minimal"}

    sent.clear()
    gemini.GeminiProvider("gemini-3.8-flash", "k").complete("p", TOY_SCHEMA)
    assert "temperature" not in sent
    assert sent["thinkingConfig"] == {"thinkingLevel": "low"}

    sent.clear()
    gemini.GeminiProvider("gemini-2.5-flash", "k").complete("p", TOY_SCHEMA)
    assert sent["temperature"] == 0
    assert "thinkingConfig" not in sent
