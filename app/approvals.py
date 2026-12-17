"""Approvals bound to the config + code hash, and the expected-count rule (FR10).

Count rule: a mismatch is ``|actual - expected| > max(20% of expected, 5)``. For a range, the
distance is to the nearer bound and the tolerance uses that bound. "unsure" skips the check. An
unknown actual count (e.g. members forbidden) never matches.
"""

import json
import sqlite3
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ExpectedCount:
    kind: str  # exact | range | unsure
    min: int | None = None
    max: int | None = None

    def to_dict(self) -> dict[str, Any]:
        if self.kind == "exact":
            return {"kind": "exact", "value": self.min}
        if self.kind == "range":
            return {"kind": "range", "min": self.min, "max": self.max}
        return {"kind": "unsure"}


def _count(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a whole number of 0 or more")
    return value


def parse_expected(raw: Any) -> ExpectedCount:
    if not isinstance(raw, dict):
        raise ValueError("expected_count must be an object")
    kind = raw.get("kind")
    if kind == "exact":
        n = _count(raw.get("value"), "value")
        return ExpectedCount("exact", n, n)
    if kind == "range":
        lo, hi = _count(raw.get("min"), "min"), _count(raw.get("max"), "max")
        if lo > hi:
            raise ValueError("min must not be above max")
        return ExpectedCount("range", lo, hi)
    if kind == "unsure":
        return ExpectedCount("unsure")
    raise ValueError("kind must be exact, range or unsure")


def _tolerance(expected: int) -> float:
    return max(0.2 * expected, 5)


def count_check(actual: int | None, expected: ExpectedCount) -> str:
    """``match``, ``mismatch`` or ``not_checked``."""
    if expected.kind == "unsure":
        return "not_checked"
    if actual is None:
        return "mismatch"
    assert expected.min is not None and expected.max is not None
    if actual < expected.min:
        bound = expected.min
    elif actual > expected.max:
        bound = expected.max
    else:
        return "match"
    return "mismatch" if abs(actual - bound) > _tolerance(bound) else "match"


def record_approval(
    conn: sqlite3.Connection,
    job_id: str,
    kind: str,
    content_hash: str,
    expected: ExpectedCount | None = None,
    acknowledgment: str | None = None,
) -> int:
    with conn:
        cur = conn.execute(
            "INSERT INTO approvals (job_id, kind, content_hash, expected_count, acknowledgment)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                job_id,
                kind,
                content_hash,
                json.dumps(expected.to_dict()) if expected else None,
                acknowledgment,
            ),
        )
    return int(cur.lastrowid or 0)


def valid_approvals(conn: sqlite3.Connection, job_id: str, current_hash: str | None) -> set[str]:
    """Approvals that still hold: bound to the current hash. Results need a valid plan too."""
    if current_hash is None:
        return set()
    rows = conn.execute(
        "SELECT kind FROM approvals WHERE job_id = ? AND content_hash = ?", (job_id, current_hash)
    ).fetchall()
    kinds = {r["kind"] for r in rows}
    if "plan" not in kinds:
        return set()
    return kinds
