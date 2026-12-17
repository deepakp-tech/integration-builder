"""Pick the 3-6 GET operations a connector needs, with security schemes and referenced schemas."""

import re
from dataclasses import dataclass
from typing import Any

from builder.spec_index import Operation, SpecIndex

# For each need, patterns in order of preference; the shortest matching path wins.
INTENTS: dict[str, tuple[str, ...]] = {
    "current_user": (r"/users/me$", r"/me$"),
    "members": (
        r"/organization_memberships$",
        r"/organi[sz]ations/\{[^}]+\}/(members|memberships|users)$",
        r"^(/v\d+)?/(members|users)$",
    ),
    "invitations": (r"/invitations$", r"/invites$"),
    "usage": (r"/scheduled_events$", r"/(usage|activity|activities)$", r"/events$"),
}
MIN_OPERATIONS, MAX_OPERATIONS = 3, 6
_PREFIX = "#/components/schemas/"


class RetrievalError(ValueError):
    """Too few relevant operations were found in the spec."""


@dataclass
class Retrieved:
    operations: list[Operation]
    security_schemes: dict[str, Any]
    schemas: dict[str, Any]
    index: SpecIndex


def _pick(index: SpecIndex, patterns: tuple[str, ...]) -> Operation | None:
    for pattern in patterns:
        hits = [
            op
            for (method, path), op in index.operations.items()
            if method == "GET" and re.search(pattern, path)
        ]
        if hits:
            return min(hits, key=lambda op: (len(op.path), op.path))
    return None


def _refs(index: SpecIndex, node: Any, out: dict[str, Any]) -> None:
    if isinstance(node, dict):
        ref = node.get("$ref", "")
        if ref.startswith(_PREFIX):
            name = ref[len(_PREFIX) :]
            if name not in out:
                out[name] = index.deref(node)
                _refs(index, out[name], out)
        for value in node.values():
            _refs(index, value, out)
    elif isinstance(node, list):
        for value in node:
            _refs(index, value, out)


def retrieve(index: SpecIndex) -> Retrieved:
    ops: list[Operation] = []
    for patterns in INTENTS.values():
        op = _pick(index, patterns)
        if op and op not in ops:
            ops.append(op)
    ops = ops[:MAX_OPERATIONS]
    if len(ops) < MIN_OPERATIONS:
        raise RetrievalError(f"found only {len(ops)} relevant operations")

    declared = index.security_schemes()
    used = {
        name
        for op in ops
        for requirement in op.definition.get("security", index.doc.get("security", []))
        for name in requirement
    }
    schemes = {k: v for k, v in declared.items() if not used or k in used}

    schemas: dict[str, Any] = {}
    for op in ops:
        _refs(index, op.definition, schemas)
    return Retrieved(ops, schemes, schemas, index)
