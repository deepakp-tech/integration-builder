"""Provider-agnostic model adapter (FR21). Every model call in the project goes through here.

Provider and model come from env (``MODEL_PROVIDER``, ``MODEL_NAME``). Each call is validated
against the caller's JSON schema and logged as one JSON line with tokens and cost; the prompt
text and output are never logged. If the primary raises a provider error or returns
schema-invalid output, ``FALLBACK_PROVIDER`` is tried once.
"""

import json
import logging
import math
import os
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

import jsonschema
from pydantic import BaseModel

log = logging.getLogger("model.adapter")


class ProviderError(Exception):
    """The provider failed (network, HTTP status, unparseable body, missing key)."""


class SchemaInvalidOutput(Exception):
    """The provider returned JSON that does not match the requested schema."""

    def __init__(self, message: str, output: Any = None, path: str = "") -> None:
        super().__init__(message)
        self.output = output
        self.path = path


class SecretInPromptError(Exception):
    """The prompt contains a bearer token or Authorization header; it was not sent."""


class Usage(BaseModel):
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    latency_ms: int
    fallback_used: bool = False


class Provider(Protocol):
    name: str
    model: str

    def complete(self, prompt: str, json_schema: dict[str, Any]) -> tuple[Any, int, int]:
        """Return (parsed JSON, input tokens, output tokens)."""
        ...


_SECRET_PATTERNS = [
    re.compile(r"\bbearer\s+[A-Za-z0-9\-._~+/]{6,}=*", re.I),
    re.compile(r"\bauthorization\b\s*[\"']?\s*:", re.I),
]


def _guard_secrets(prompt: str) -> None:
    if any(p.search(prompt) for p in _SECRET_PATTERNS):
        raise SecretInPromptError("prompt contains a bearer token or Authorization header")


def _require_key(var: str) -> str:
    key = os.environ.get(var)
    if not key:
        raise ProviderError(f"{var} is not set")
    return key


DEFAULT_TIMEOUT_SECONDS = 90.0
OUTPUT_RESERVE_TOKENS = 2500  # room for the reply within a provider's per-request limit


def _request_limit(provider: Provider) -> int | None:
    """The provider's per-request token limit; ``FALLBACK_MAX_REQUEST_TOKENS`` overrides it."""
    declared = getattr(provider, "max_request_tokens", None)
    raw = os.environ.get("FALLBACK_MAX_REQUEST_TOKENS", "").strip()
    return int(raw) if raw else declared


def _request_tokens(prompt: str, json_schema: dict[str, Any]) -> int:
    """Deliberately high estimate (3 characters a token) of prompt, schema and reply."""
    size = len(prompt) + len(json.dumps(json_schema, separators=(",", ":")))
    return math.ceil(size / 3) + OUTPUT_RESERVE_TOKENS


def _timeout() -> float:
    raw = os.environ.get("MODEL_TIMEOUT_SECONDS", "").strip()
    if not raw:
        return DEFAULT_TIMEOUT_SECONDS
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"MODEL_TIMEOUT_SECONDS must be a number, got {raw!r}") from None
    if value <= 0:
        raise ValueError("MODEL_TIMEOUT_SECONDS must be positive")
    return value


def _build(name: str, model: str) -> Provider:
    if name == "fake":
        from model.providers.fake import FakeProvider

        return FakeProvider(Path(os.environ.get("FAKE_RECORDINGS_DIR", "recordings/model")), model)
    if name == "gemini":
        from model.providers.gemini import GeminiProvider

        return GeminiProvider(model, _require_key("GEMINI_API_KEY"), _timeout())
    if name == "groq":
        from model.providers.groq import GroqProvider

        return GroqProvider(model, _require_key("GROQ_API_KEY"), _timeout())
    if name == "anthropic":
        raise NotImplementedError("anthropic is a config slot only in the MVP")
    raise ValueError(f"unknown MODEL_PROVIDER {name!r}")


def get_provider() -> Provider:
    name = os.environ.get("MODEL_PROVIDER", "").strip().lower()
    model = os.environ.get("MODEL_NAME", "").strip()
    if not name or not model:
        raise ValueError("MODEL_PROVIDER and MODEL_NAME must be set")
    return _build(name, model)


def get_fallback_provider() -> Provider | None:
    name = os.environ.get("FALLBACK_PROVIDER", "").strip().lower()
    if not name:
        return None
    model = os.environ.get("FALLBACK_MODEL_NAME", "").strip()
    if not model:
        raise ValueError("FALLBACK_MODEL_NAME must be set when FALLBACK_PROVIDER is set")
    return _build(name, model)


def _price(var: str) -> float:
    raw = os.environ.get(var, "").strip()
    return float(raw) if raw else 0.0


def _cost(input_tokens: int, output_tokens: int) -> float:
    return (
        input_tokens * _price("MODEL_PRICE_IN_PER_MTOK")
        + output_tokens * _price("MODEL_PRICE_OUT_PER_MTOK")
    ) / 1_000_000


def _call(
    provider: Provider,
    prompt: str,
    json_schema: dict[str, Any],
    fallback_used: bool,
    clean: Callable[[Any], None] | None = None,
) -> tuple[Any, Usage]:
    start = time.monotonic()
    status = "ok"
    in_tok = out_tok = 0
    try:
        obj, in_tok, out_tok = provider.complete(prompt, json_schema)
        if clean is not None:
            clean(obj)
        try:
            jsonschema.validate(obj, json_schema)
        except jsonschema.ValidationError as e:
            status = "schema_invalid"
            path = ".".join(str(part) for part in e.absolute_path)
            raise SchemaInvalidOutput(e.message, output=obj, path=path) from None
        return obj, _usage(provider, in_tok, out_tok, start, fallback_used)
    except ProviderError:
        status = "provider_error"
        raise
    finally:
        usage = _usage(provider, in_tok, out_tok, start, fallback_used)
        log.info(json.dumps({"event": "model_call", "status": status, **usage.model_dump()}))


def _usage(provider: Provider, in_tok: int, out_tok: int, start: float, fb: bool) -> Usage:
    return Usage(
        provider=provider.name,
        model=provider.model,
        input_tokens=in_tok,
        output_tokens=out_tok,
        cost_usd=_cost(in_tok, out_tok),
        latency_ms=int((time.monotonic() - start) * 1000),
        fallback_used=fb,
    )


def complete_structured(
    prompt: str, json_schema: dict[str, Any], clean: Callable[[Any], None] | None = None
) -> tuple[Any, Usage]:
    """Return JSON matching ``json_schema`` and the call's usage. Refuses prompts with secrets.

    ``clean`` may tidy the parsed answer in place; the full schema check runs after it."""
    _guard_secrets(prompt)
    primary = get_provider()
    try:
        return _call(primary, prompt, json_schema, fallback_used=False, clean=clean)
    except (ProviderError, SchemaInvalidOutput) as err:
        fallback = get_fallback_provider()
        if fallback is None:
            raise
        limit = _request_limit(fallback)
        needed = _request_tokens(prompt, json_schema)
        if limit is not None and needed > limit:
            log.warning(
                json.dumps(
                    {
                        "event": "model_fallback_skipped",
                        "to_provider": fallback.name,
                        "reason": "prompt_too_large",
                        "estimated_tokens": needed,
                        "limit_tokens": limit,
                    }
                )
            )
            msg = (
                f"{err}; fallback {fallback.name} skipped: the request is about {needed} tokens"
                f" and its limit is {limit}"
            )
            if isinstance(err, SchemaInvalidOutput):
                raise SchemaInvalidOutput(msg, output=err.output, path=err.path) from err
            raise type(err)(msg) from err
        log.warning(
            json.dumps(
                {
                    "event": "model_fallback",
                    "from_provider": primary.name,
                    "to_provider": fallback.name,
                    "reason": type(err).__name__,
                }
            )
        )
        return _call(fallback, prompt, json_schema, fallback_used=True, clean=clean)
