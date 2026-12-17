"""Deterministic checks of a profile against the spec (FR3). No model, no scores.

The model's profile is never edited: checks are returned beside it.

Two checks go beyond "the field exists". A mapping into a required standard field must read a field
the spec guarantees on every record (it is in ``required`` at each level, where the schema declares
``required``), because one record without it stops the whole run. And every value the spec lists
for a value-mapped field needs a mapping, unless the step's request filters to other values.
"""

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from builder.profile import validate_profile
from builder.shapes import merge_schema
from builder.spec_index import Operation, SpecIndex
from ce_runtime.jsonpath import compile_path
from schema import UsageMetric, User

_PARAM = re.compile(r"\{([^}]*)\}")
_REF = re.compile(r"\{([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\}")
_WINDOW = {"window.start", "window.end"}
_MODELS = {"User": User, "UsageMetric": UsageMetric}


@dataclass
class Check:
    kind: str  # path | parameter | jsonpath | enum
    step_id: str
    target: str
    ok: bool
    detail: str = ""
    spec_path: str | None = None  # the spec's own path, with its parameter names
    model: str | None = None  # mapping checks: which mapping (model, mapping_step, field) failed
    mapping_step: str | None = None
    field: str | None = None
    part: str | None = None  # "pagination" when the profile's pagination block is at fault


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


def _required_names(index: SpecIndex, schema: Any) -> set[str] | None:
    """Properties the schema guarantees; None when it declares no ``required`` at all."""
    schema = index.deref(schema) or {}
    found: set[str] | None = set(schema["required"]) if "required" in schema else None
    for part in schema.get("allOf", []):
        names = _required_names(index, part)
        if names is not None:
            found = (found or set()) | names
    branches = [
        b
        for key in ("oneOf", "anyOf")
        for b in schema.get(key, [])
        if (index.deref(b) or {}).get("type") != "null"
    ]
    if branches:
        each = [_required_names(index, b) for b in branches]
        if all(n is not None for n in each):
            found = (found or set()) | set.intersection(*each)
    return found


def _guaranteed(index: SpecIndex, schema: Any, path: str) -> bool:
    node = schema
    for token in compile_path(path):
        merged = merge_schema(index, node)
        if isinstance(token, str) and token != "*":
            required = _required_names(index, node)
            if required is not None and token not in required:
                return False
            node = merged.get("properties", {}).get(token)
        else:
            node = merged.get("items")
    return True


def _unmapped(index: SpecIndex, step: dict, record: Any, row: dict) -> list[str]:
    """Spec values of the mapped source that the value map does not cover."""
    transform = row["transform"]
    if not isinstance(transform, dict) or "map" not in transform:
        return []
    values = merge_schema(index, _resolve(index, record, row["source"])).get("enum") or []
    values = [str(v) for v in values if v is not None]
    name = row["source"].rsplit(".", 1)[-1]
    fixed = step["params"].get(name) if row["source"] == f"$.{name}" else None
    if isinstance(fixed, str) and fixed in values:
        values = [fixed]  # the request only returns records with this value
    return [v for v in values if v not in transform["map"]]


def verify(profile: dict[str, Any], index: SpecIndex) -> VerificationResult:
    """Raises ``jsonschema.ValidationError`` for invalid profiles, including any score field."""
    validate_profile(profile)
    if profile["result"] != "supported":
        return VerificationResult(verified=False)

    checks: list[Check] = []
    pagination = profile["pagination"]
    items: dict[str, Any] = {}  # step id -> schema of one extracted record
    bindings: dict[str, str] = {s["bind_as"]: s["id"] for s in profile["steps"] if s["bind_as"]}

    def add(kind, step_id, target, ok, detail="", spec_path=None, **where):
        checks.append(Check(kind, step_id, target, ok, "" if ok else detail, spec_path, **where))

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
            add("parameter", sid, size, size in query, "page size parameter not accepted",
                part="pagination")  # fmt: skip
            found = _resolve(index, response, pagination["next"]) is not None
            add("jsonpath", sid, pagination["next"], found, "not in the response",
                part="pagination")  # fmt: skip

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
    steps = {s["id"]: s for s in profile["steps"]}
    for model, rows in profile["mappings"].items():
        for row in rows:
            if "source" not in row:
                continue
            target = _MODELS[model].model_fields.get(row["target"])
            where = {"model": model, "mapping_step": row["step"], "field": row["target"]}
            for sid in filter(None, (row["step"], fallbacks.get(row["step"]))):
                record = items.get(sid)
                found = record is not None and _resolve(index, record, row["source"]) is not None
                detail, ok = "not in the step's records", found
                if found and target is not None and target.is_required():
                    ok = _guaranteed(index, record, row["source"])
                    detail = (
                        f"the spec does not guarantee this field on every record, and {model}."
                        f"{row['target']} is required"
                    )
                add("jsonpath", sid, row["source"], ok, detail, **where)
                if found and (missing := _unmapped(index, steps[sid], record, row)):
                    add("enum", sid, row["source"], False,
                        f"no mapping for the values {', '.join(missing)}", **where)  # fmt: skip

    return VerificationResult(all(c.ok for c in checks), checks)
