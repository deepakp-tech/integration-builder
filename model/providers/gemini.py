"""Gemini via the REST API in JSON mode.

The schema is not sent as ``responseJsonSchema``: with it, long answers were often cut off at the
output limit. The caller's prompt carries the schema and the adapter validates the output in full.
"""

import json
import logging
from typing import Any

import httpx

from model.adapter import ProviderError

log = logging.getLogger("model.adapter.gemini")
MAX_OUTPUT_TOKENS = 8192
BASE = "https://generativelanguage.googleapis.com/v1beta/models"


def _error_message(response: httpx.Response) -> str:
    """Only Google's ``error.message`` field, shortened; nothing else from the body."""
    try:
        return str(response.json()["error"]["message"])[:500]
    except (ValueError, KeyError, TypeError):
        return "no error message"


def _finish_reason(data: Any) -> str:
    """Why Gemini stopped: reason codes and token counts only, never response text."""
    if not isinstance(data, dict):
        return "body is not JSON"
    candidates = data.get("candidates") or [{}]
    parts = [f"finishReason={candidates[0].get('finishReason', 'none')}"]
    if block := data.get("promptFeedback", {}).get("blockReason"):
        parts.append(f"blockReason={block}")
    usage = data.get("usageMetadata", {})
    for key in ("candidatesTokenCount", "thoughtsTokenCount"):
        if key in usage:
            parts.append(f"{key}={usage[key]}")
    return ", ".join(parts)


class GeminiProvider:
    name = "gemini"

    def __init__(self, model: str, api_key: str, timeout: float = 90.0) -> None:
        self.model = model
        self._key = api_key
        self.timeout = timeout

    def complete(self, prompt: str, json_schema: dict[str, Any]) -> tuple[Any, int, int]:
        gen_config: dict[str, Any] = {
            "responseMimeType": "application/json",
            "maxOutputTokens": MAX_OUTPUT_TOKENS,
        }
        # Gemini 3 models deprecate explicit temperature=0 and default to heavy thinking that can
        # exhaust maxOutputTokens; cap thinking effort per tier while keeping maxOutputTokens=8192.
        if self.model.startswith("gemini-3"):
            level = "minimal" if "lite" in self.model else "low"
            gen_config["thinkingConfig"] = {"thinkingLevel": level}
        else:
            gen_config["temperature"] = 0
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": gen_config,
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
            reason = _error_message(r).replace(self._key, "[redacted]")
            log.warning(
                json.dumps({"event": "gemini_error", "status": r.status_code, "message": reason})
            )
            raise ProviderError(f"gemini returned HTTP {r.status_code}: {reason}")
        data: Any = None
        try:
            data = r.json()
            log.info(json.dumps({"event": "gemini_finish", "detail": _finish_reason(data)}))
            text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
            obj = json.loads(text)
        except (KeyError, IndexError, ValueError) as e:
            raise ProviderError(
                f"gemini response not parseable: {type(e).__name__} ({_finish_reason(data)})"
            ) from None
        usage = data.get("usageMetadata", {})
        return obj, usage.get("promptTokenCount", 0), usage.get("candidatesTokenCount", 0)
