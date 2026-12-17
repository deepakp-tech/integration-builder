"""Groq via its OpenAI-compatible chat completions API in JSON-schema mode."""

import json
from typing import Any

import httpx

from model.adapter import ProviderError

URL = "https://api.groq.com/openai/v1/chat/completions"


class GroqProvider:
    name = "groq"
    max_request_tokens = 8000  # free-tier per-minute limit; override FALLBACK_MAX_REQUEST_TOKENS

    def __init__(self, model: str, api_key: str, timeout: float = 90.0) -> None:
        self.model = model
        self._key = api_key
        self.timeout = timeout

    def complete(self, prompt: str, json_schema: dict[str, Any]) -> tuple[Any, int, int]:
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "output", "schema": json_schema},
            },
        }
        try:
            r = httpx.post(
                URL,
                headers={"Authorization": f"Bearer {self._key}"},
                json=body,
                timeout=self.timeout,
            )
        except httpx.HTTPError as e:
            raise ProviderError(f"groq request failed: {type(e).__name__}") from None
        if r.status_code != 200:
            raise ProviderError(f"groq returned HTTP {r.status_code}")
        try:
            data = r.json()
            obj = json.loads(data["choices"][0]["message"]["content"])
        except (KeyError, IndexError, ValueError, TypeError) as e:
            raise ProviderError(f"groq response not parseable: {type(e).__name__}") from None
        usage = data.get("usage", {})
        return obj, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
