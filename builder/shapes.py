"""Redacted shapes for the model: field names, types and spec examples only.

Built from the spec alone, so no recorded value can enter. Descriptions, summaries, defaults,
body examples and vendor extensions are dropped.
"""

import json
import re
from typing import Any

from builder.retrieve import Retrieved
from builder.spec_index import Operation, SpecIndex

MAX_DEPTH = 6
MAX_EXAMPLE_CHARS = 120
_SECRET = re.compile(r"bearer\s+\S+|authorization\s*[\"']?\s*:", re.I)


def _scrub(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value)
    return "[redacted]" if _SECRET.search(text) else text[:MAX_EXAMPLE_CHARS]


def merge_schema(index: SpecIndex, schema: Any) -> dict[str, Any]:
    """Deref and flatten allOf/oneOf/anyOf into one schema."""
    schema = index.deref(schema) or {}
    combined = [s for k in ("allOf", "oneOf", "anyOf") for s in schema.get(k, [])]
    if not combined:
        return schema
    out = {k: v for k, v in schema.items() if k not in ("allOf", "oneOf", "anyOf")}
    types: list[str] = []
    for part in combined:
        part = merge_schema(index, part)
        out.setdefault("properties", {}).update(part.get("properties", {}))
        kind = part.get("type")
        types += kind if isinstance(kind, list) else [kind] if kind else []
        for key in ("items", "format", "enum", "example", "examples"):
            if key in part:
                out.setdefault(key, part[key])
    if types and "type" not in out:
        out["type"] = list(dict.fromkeys(types))
    return out


def _leaf(schema: dict[str, Any]) -> str:
    kind = schema.get("type") or "any"
    text = "|".join(kind) if isinstance(kind, list) else kind
    if schema.get("format"):
        text += f" ({schema['format']})"
    if schema.get("enum"):
        text += " one of " + ", ".join(_scrub(v) for v in schema["enum"])
    example = schema.get("example")
    if example is None and isinstance(schema.get("examples"), list) and schema["examples"]:
        example = schema["examples"][0]
    if example is not None and not isinstance(example, (dict, list)):
        text += f" e.g. {_scrub(example)}"
    return text


def _shape(index: SpecIndex, schema: Any, seen: tuple[str, ...] = (), depth: int = 0) -> Any:
    ref = schema.get("$ref") if isinstance(schema, dict) else None
    if ref:
        if ref in seen:
            return "object (recursive)"
        seen = (*seen, ref)
    schema = merge_schema(index, schema)
    if depth >= MAX_DEPTH:
        return "..."
    if schema.get("properties"):
        return {
            name: _shape(index, sub, seen, depth + 1) for name, sub in schema["properties"].items()
        }
    if "items" in schema:
        return [_shape(index, schema["items"], seen, depth + 1)]
    return _leaf(schema)


def _parameter(index: SpecIndex, param: dict[str, Any]) -> dict[str, Any]:
    schema = merge_schema(index, param.get("schema") or param)
    out = {"name": param["name"], "in": param["in"], "type": _leaf(schema)}
    if param.get("required"):
        out["required"] = True
    return out


def _operation(index: SpecIndex, op: Operation) -> dict[str, Any]:
    schema = index.response_schema(op)
    return {
        "method": op.method,
        "path": op.path,
        "parameters": [_parameter(index, p) for p in op.definition.get("parameters", [])],
        "response": _shape(index, schema) if schema else None,
    }


def build_shapes(retrieved: Retrieved) -> dict[str, Any]:
    index = retrieved.index
    servers = index.doc.get("servers", [])
    return {
        "base_url": servers[0]["url"] if servers else None,
        "security_schemes": {
            name: {k: s[k] for k in ("type", "scheme", "in") if k in s}
            for name, s in retrieved.security_schemes.items()
        },
        "operations": [_operation(index, op) for op in retrieved.operations],
    }
