"""Validate a connector profile: JSON Schema, then cross-references it cannot express."""

import json
from functools import cache
from pathlib import Path
from typing import Any

import jsonschema

SCHEMA_PATH = Path(__file__).with_name("profile_schema.json")


@cache
def _validator() -> jsonschema.Draft202012Validator:
    return jsonschema.Draft202012Validator(json.loads(SCHEMA_PATH.read_text()))


def validate_profile(doc: dict[str, Any]) -> None:
    """Raise ``jsonschema.ValidationError`` if the profile is invalid."""
    _validator().validate(doc)
    steps = doc.get("steps", [])
    ids = [s["id"] for s in steps]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise jsonschema.ValidationError(f"duplicate step ids: {sorted(dupes)}")
    for s in steps:
        on_403 = s["on_403"]
        if isinstance(on_403, dict):
            target = on_403["fallback"]
            if target not in ids:
                raise jsonschema.ValidationError(
                    f"step {s['id']!r}: on_403 fallback {target!r} is not a step id"
                )
            if target == s["id"]:
                raise jsonschema.ValidationError(f"step {s['id']!r}: falls back to itself")
    for model, rows in doc.get("mappings", {}).items():
        for row in rows:
            if row["step"] not in ids:
                raise jsonschema.ValidationError(
                    f"{model}.{row['target']}: mapping step {row['step']!r} is not a step id"
                )
