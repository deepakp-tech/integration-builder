"""Gemini via the REST API in schema mode (generationConfig.responseJsonSchema).

The schema is sent as written ($defs/$ref intact); the adapter validates the output in full.
"""

import json
from typing import Any

import httpx

from model.adapter import ProviderError

BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiProvider:
    name = "gemini"

    def __init__(self, model: str, api_key: str, timeout: float = 90.0) -> None:
        self.model = model
        self._key = api_key
        self.timeout = timeout

    def complete(self, prompt: str, json_schema: dict[str, Any]) -> tuple[Any, int, int]:
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": json_schema,
                "temperature": 0,
            },
        }
        try:
            r = httpx.post(
                f"{BASE}/{self.model}:generateContent",
                headers={"x-goog-api-key": self._key},
                json=body,
                timeout=self.timeout,
            )
        except httpx.HTTPError as e:
            raise ProviderError(f"gemini request failed: {type(e).__name__}") from None
        if r.status_code != 200:
            raise ProviderError(f"gemini returned HTTP {r.status_code}")
        try:
            data = r.json()
            text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
            obj = json.loads(text)
        except (KeyError, IndexError, ValueError) as e:
            raise ProviderError(f"gemini response not parseable: {type(e).__name__}") from None
        usage = data.get("usageMetadata", {})
        return obj, usage.get("promptTokenCount", 0), usage.get("candidatesTokenCount", 0)
