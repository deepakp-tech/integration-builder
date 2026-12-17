"""Helpers for live record runs: page size 1, consistent pseudonyms, the reset-header format."""

import copy
import hashlib
import hmac
import json
import os
import re
from pathlib import Path
from typing import Any

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
ALIAS_PREFIX = "a11a5000-0000-4000-8000-"
ALIAS_ID = re.compile(re.escape(ALIAS_PREFIX) + r"[0-9a-f]{12}")
PERSONAL_KEYS = frozenset(
    {
        "name",
        "user_name",
        "first_name",
        "last_name",
        "slug",
        "scheduling_url",
        "avatar_url",
        "join_url",
        "location",
        "description",
        "meeting_notes_plain",
        "meeting_notes_html",
        "text_reminder_number",
        "cancel_url",
        "reschedule_url",
    }
)


class Pseudonymizer:
    """Replaces emails, IDs and personal fields with aliases, consistently within one recording.

    IDs (UUIDs, wherever they appear: bare, in URIs, in encoded query strings, in request paths)
    become ``a11a5000-0000-4000-8000-<12 hex>``, the same alias everywhere.

    Aliases are keyed with a random secret that is never saved, so they cannot be reversed by
    hashing guesses, and the same email maps to the same alias across every recorded body.
    """

    def __init__(self) -> None:
        self._key = os.urandom(16)
        self._real_ids: set[str] = set()

    def _tag(self, value: str, n: int) -> str:
        return hmac.new(self._key, value.encode(), hashlib.sha256).hexdigest()[:n]

    def email(self, value: str) -> str:
        return f"user-{self._tag(value.lower(), 10)}@example.com"

    def id(self, value: str) -> str:
        value = value.lower()
        if ALIAS_ID.fullmatch(value):
            return value
        self._real_ids.add(value)
        return ALIAS_PREFIX + self._tag(value, 12)

    def real_id_hashes(self) -> list[str]:
        """SHA-256 of every real ID replaced so far (for leak tests; never the IDs)."""
        return sorted(hashlib.sha256(v.encode()).hexdigest() for v in self._real_ids)

    def _text(self, value: str) -> str:
        value = EMAIL.sub(lambda m: self.email(m.group(0)), value)
        return UUID.sub(lambda m: self.id(m.group(0)), value)

    def _walk(self, value: Any, key: str | None = None) -> Any:
        if isinstance(value, dict):
            return {k: self._walk(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [self._walk(v, key) for v in value]
        if isinstance(value, str):
            if key in PERSONAL_KEYS and not EMAIL.fullmatch(value):
                return f"redacted-{self._tag(value, 8)}"
            return self._text(value)
        return value

    def __call__(self, body: Any) -> Any:
        return self._walk(copy.deepcopy(body))


def with_page_size(profile: dict[str, Any]) -> dict[str, Any]:
    """A copy whose paging steps ask for the sandbox page size, so every entity pages."""
    out = copy.deepcopy(profile)
    pag = out["pagination"]
    for step in out["steps"]:
        if step["paginate"]:
            step["params"][pag["page_size_param"]] = pag["sandbox_page_size"]
    return out


def describe_reset(header: str, value: str | None) -> dict[str, Any]:
    if value is None:
        fmt = "absent"
    else:
        try:
            number = float(value)
        except ValueError:
            fmt = "unrecognized"
        else:
            fmt = "epoch_seconds" if number > 1e9 else "seconds_until_reset"
    return {"header": header, "value": value, "format": fmt}


def reset_header_report(directory: Path, header: str) -> dict[str, Any]:
    """The reset header as recorded: its format and the values seen across responses."""
    values: list[str] = []
    for f in sorted(Path(directory).glob("*.json")):
        data = json.loads(f.read_text())
        if "response" not in data:
            continue
        value = data["response"].get("headers", {}).get(header.lower())
        if value is not None:
            values.append(value)
    report = describe_reset(header, values[0] if values else None)
    report["formats_seen"] = sorted({describe_reset(header, v)["format"] for v in values})
    report["responses_with_header"] = len(values)
    return report
