"""Deterministic checks of a profile against the spec (FR3). No model, no scores.

The model's profile is never edited: checks are returned beside it.
"""

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from builder.profile import validate_profile
from builder.shapes import merge_schema
from builder.spec_index import Operation, SpecIndex
from ce_runtime.jsonpath import compile_path

_PARAM = re.compile(r"\{([^}]*)\}")
_REF = re.compile(r"\{([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\}")
_WINDOW = {"window.start", "window.end"}


@dataclass
class Check:
    kind: str  # path | parameter | jsonpath
    step_id: str
    target: str
    ok: bool
    detail: str = ""
    spec_path: str | None = None  # the spec's own path, with its parameter names


@dataclass
class VerificationResult:
    verified: bool
    checks: list[Check] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _normalise(path: str) -> str:
    return _PARAM.sub("{}", path)


def _find_operation(index: SpecIndex, method: str, path: str) -> Operation | None:
    exact = index.operations.get((method, path))
    if exact:
        return exact
    matches = [
        op
        for (m, p), op in index.operations.items()
        if m == method and _normalise(p) == _normalise(path)
    ]
    return matches[0] if len(matches) == 1 else None


def _resolve(index: SpecIndex, schema: Any, path: str) -> Any:
    """The schema a JSONPath selects, or None if the response schema does not have it."""
    try:
        tokens = compile_path(path)
    except ValueError:
        return None
    node = schema
    for token in tokens:
        merged = merge_schema(index, node)
        if isinstance(token, str) and token != "*":
            node = merged.get("properties", {}).get(token)
        else:
            node = merged.get("items")
        if node is None:
            return None
    return node


def verify(profile: dict[str, Any], index: SpecIndex) -> VerificationResult:
    """Raises ``jsonschema.ValidationError`` for invalid profiles, including any score field."""
    validate_profile(profile)
    if profile["result"] != "supported":
        return VerificationResult(verified=False)

    checks: list[Check] = []
    pagination = profile["pagination"]
    items: dict[str, Any] = {}  # step id -> schema of one extracted record
    bindings: dict[str, str] = {s["bind_as"]: s["id"] for s in profile["steps"] if s["bind_as"]}

    def add(kind, step_id, target, ok, detail="", spec_path=None):
        checks.append(Check(kind, step_id, target, ok, "" if ok else detail, spec_path))

    for step in profile["steps"]:
        sid = step["id"]
        op = _find_operation(index, step["method"], step["path"])
        add("path", sid, f"{step['method']} {step['path']}", op is not None,
            "not in the spec", op.path if op else None)  # fmt: skip
        if op is None:
            continue

        query = {p["name"] for p in op.definition["parameters"] if p.get("in") == "query"}
        for name in step["params"]:
            add("parameter", sid, name, name in query, "not a query parameter of this operation")
        in_path = _PARAM.findall(step["path"])
        for name in dict.fromkeys([*in_path, *step["path_bindings"]]):
            add("parameter", sid, name, name in in_path and name in step["path_bindings"],
                "path parameter and binding do not match")  # fmt: skip

        response = index.response_schema(op)
        items[sid] = _resolve(index, response, step["extract"])
        add("jsonpath", sid, step["extract"], items[sid] is not None, "not in the response")
        if step["paginate"]:
            size = pagination["page_size_param"]
            add("parameter", sid, size, size in query, "page size parameter not accepted")
            found = _resolve(index, response, pagination["next"]) is not None
            add("jsonpath", sid, pagination["next"], found, "not in the response")

        refs = [r for v in step["params"].values() if isinstance(v, str) for r in _REF.findall(v)]
        for ref in [*refs, *step["path_bindings"].values()]:
            if ref in _WINDOW:
                continue
            name, _, rest = ref.partition(".")
            source = items.get(bindings.get(name, ""))
            ok = source is not None and (
                not rest or _resolve(index, source, f"$.{rest}") is not None
            )
            add("jsonpath", sid, ref, ok, "no earlier step binds this value")

    fallbacks = {
        s["id"]: s["on_403"]["fallback"] for s in profile["steps"] if isinstance(s["on_403"], dict)
    }
    for rows in profile["mappings"].values():
        for row in rows:
            if "source" not in row:
                continue
            for sid in filter(None, (row["step"], fallbacks.get(row["step"]))):
                record = items.get(sid)
                ok = record is not None and _resolve(index, record, row["source"]) is not None
                add("jsonpath", sid, row["source"], ok, "not in the step's records")

    return VerificationResult(all(c.ok for c in checks), checks)
