"""Render a verified connector config into readable Python that imports ``ce_runtime``.

Fixed code, no model: the same config (whatever its key order) gives byte-identical code.
``hash`` = SHA-256 of the canonical config JSON followed by the code, so approvals can be tied to
both. The rendered file never holds a token: auth is added by the egress guard.
"""

import hashlib
import json
from dataclasses import dataclass
from typing import Any

import jsonschema

from builder.profile import validate_profile

INDENT = "    "


class RenderError(ValueError):
    """The config is not a valid connector profile."""


@dataclass(frozen=True)
class Rendered:
    code: str
    hash: str


def canonical_config(profile: dict[str, Any]) -> str:
    return json.dumps(profile, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def connector_hash(profile: dict[str, Any], code: str) -> str:
    return hashlib.sha256(canonical_config(profile).encode() + code.encode()).hexdigest()


def _literal(value: Any, depth: int = 0) -> str:
    """A Python literal with sorted keys, one item per line, trailing commas."""
    pad, inner = INDENT * depth, INDENT * (depth + 1)
    if isinstance(value, dict):
        if not value:
            return "{}"
        items = [f"{inner}{_literal(k)}: {_literal(value[k], depth + 1)}," for k in sorted(value)]
        return "{\n" + "\n".join(items) + f"\n{pad}}}"
    if isinstance(value, list):
        if not value:
            return "[]"
        items = [f"{inner}{_literal(v, depth + 1)}," for v in value]
        return "[\n" + "\n".join(items) + f"\n{pad}]"
    if isinstance(value, bool):
        return "True" if value else "False"
    if value is None:
        return "None"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, int | float):
        return repr(value)
    raise RenderError(f"cannot render value of type {type(value).__name__}")


def _on_403(on_403: Any) -> str:
    if on_403 == "fail":
        return "on 403: stop"
    if on_403 == "mark_forbidden":
        return "on 403: mark forbidden, continue"
    return f"on 403: fall back to {on_403['fallback']} ({on_403['coverage']} coverage)"


def _summary(profile: dict[str, Any]) -> list[str]:
    owners = {
        s["on_403"]["fallback"]: s["id"] for s in profile["steps"] if isinstance(s["on_403"], dict)
    }
    lines = []
    for n, s in enumerate(profile["steps"], 1):
        notes = []
        if s["bind_as"]:
            notes.append(f"binds {s['bind_as']}")
        if s["paginate"]:
            notes.append("pages")
        if s["id"] in owners:
            notes.append(f"only when {owners[s['id']]} gets a 403")
        else:
            notes.append(_on_403(s["on_403"]))
        lines.append(f"  {n}. {s['id']}: {s['method']} {s['path']} ({'; '.join(notes)})")
    return lines


def render(profile: dict[str, Any]) -> Rendered:
    try:
        validate_profile(profile)
    except jsonschema.ValidationError as e:
        raise RenderError(f"invalid connector config: {e.message}") from e
    doc = [
        f"Connector for {profile['base_url']}, rendered from a verified config.",
        "",
        "Do not edit by hand: change the config and render again.",
        "Auth is added by the egress guard in ce_runtime; this file never holds a token.",
        "",
        "Steps:",
        *_summary(profile),
        "",
        "Maps: " + ", ".join(sorted(profile["mappings"])),
    ]
    docstring = "\n".join(doc).replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    code = f'''"""{docstring}
"""

from typing import Any

from ce_runtime.client import Client
from ce_runtime.mappings import MappedResult, map_records
from ce_runtime.steps import RunResult, run

PROFILE: dict[str, Any] = {_literal(profile)}


def run_connector(client: Client, **kwargs: Any) -> RunResult:
    """Fetch every entity. kwargs: window, checkpoint, run_id, clock, sleep, rng."""
    return run(PROFILE, client, **kwargs)


def map_output(result: RunResult, **kwargs: Any) -> MappedResult:
    """Map fetched records to the standard schema. kwargs: tenant_id, app_id, connector_version."""
    return map_records(PROFILE, result, **kwargs)
'''
    return Rendered(code=code, hash=connector_hash(profile, code))
