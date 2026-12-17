"""Replays recorded model responses keyed by a hash of (prompt, schema). Never invents output."""

import hashlib
import json
from pathlib import Path
from typing import Any


class RecordingNotFound(Exception):
    """No recording exists for this prompt and schema."""


def prompt_hash(prompt: str, json_schema: dict[str, Any]) -> str:
    canonical = json.dumps({"prompt": prompt, "schema": json_schema}, sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


class FakeProvider:
    name = "fake"

    def __init__(self, recordings_dir: Path | str, model: str = "fake") -> None:
        self.dir = Path(recordings_dir)
        self.model = model

    def _path(self, prompt: str, json_schema: dict[str, Any]) -> Path:
        return self.dir / f"{prompt_hash(prompt, json_schema)}.json"

    def complete(self, prompt: str, json_schema: dict[str, Any]) -> tuple[Any, int, int]:
        path = self._path(prompt, json_schema)
        if not path.exists():
            raise RecordingNotFound(f"no recording {path.name} in {self.dir}")
        rec = json.loads(path.read_text())
        return rec["response"], rec["input_tokens"], rec["output_tokens"]

    def save(
        self,
        prompt: str,
        json_schema: dict[str, Any],
        response: Any,
        input_tokens: int,
        output_tokens: int,
    ) -> Path:
        """Store a response (recorded from a real provider) for later replay."""
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self._path(prompt, json_schema)
        rec = {"response": response, "input_tokens": input_tokens, "output_tokens": output_tokens}
        path.write_text(json.dumps(rec, indent=2, sort_keys=True))
        return path
