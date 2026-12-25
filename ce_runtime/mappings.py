"""Apply a profile's declarative mappings to run records, producing schema.py models.

Schema-invalid records are quarantined and counted; the rest are kept. A required field whose
source is missing means the vendor changed shape, so the whole run is quarantined.
"""

import copy
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel, ValidationError

from ce_runtime.jsonpath import find, has_wildcard
from ce_runtime.steps import RunResult, spare_mappings
from ce_runtime.transforms import TransformError, apply
from schema import Provenance, UsageMetric, User, UserStatus

_MODELS: dict[str, type[BaseModel]] = {"User": User, "UsageMetric": UsageMetric}


class _RunQuarantine(Exception):
    pass


@dataclass
class MappedResult:
    users: list[User] = field(default_factory=list)
    usage: list[UsageMetric] = field(default_factory=list)
    quarantined: dict[str, int] = field(default_factory=lambda: {"User": 0, "UsageMetric": 0})
    run_quarantined: bool = False
    quarantine_reason: str | None = None
    flags: list[dict[str, Any]] = field(default_factory=list)


def _by_step(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        out.setdefault(row["step"], []).append(row)
    return out


def _fields(model: str, step: str, rows: list[dict[str, Any]], record: Any) -> dict[str, Any]:
    """Map one record; raises TransformError (record invalid) or _RunQuarantine."""
    cls = _MODELS[model]
    out: dict[str, Any] = {}
    for row in rows:
        target, transform = row["target"], row["transform"]
        if isinstance(transform, dict) and "const" in transform:
            out[target] = transform["const"]
            continue
        if transform == "count":
            continue
        matches = find(record, row["source"])
        if not matches:
            if cls.model_fields[target].is_required():
                raise _RunQuarantine(f"{model}.{target}: {row['source']} missing in step {step}")
            out[target] = apply(transform, None) if isinstance(transform, dict) else None
            continue
        if has_wildcard(row["source"]):
            out[target] = [apply(transform, m) for m in matches]
        else:
            out[target] = apply(transform, matches[0])
    return out


def map_records(
    profile: dict[str, Any],
    result: RunResult,
    *,
    tenant_id: str,
    app_id: str,
    connector_version: str,
    fetched_at: datetime | None = None,
) -> MappedResult:
    fetched_at = fetched_at or datetime.now(UTC)
    paths = {s["id"]: s["path"] for s in profile["steps"]}
    out = MappedResult()
    try:
        for model, rows in profile["mappings"].items():
            spare = spare_mappings(profile, model)
            for step, step_rows in _by_step(rows).items():
                if step in spare:
                    continue
                source_step = step if step in result.records else result.fallbacks.get(step)
                if source_step is None or source_step not in result.records:
                    continue  # forbidden or not run: nothing to map, never zero rows
                prov = Provenance(
                    endpoint=paths[source_step],
                    fetched_at=fetched_at,
                    connector_version=connector_version,
                )
                records = result.records[source_step]
                if model == "User":
                    _map_users(out, step, step_rows, records, prov, tenant_id, app_id)
                else:
                    _map_usage(out, step, step_rows, records)
    except _RunQuarantine as e:
        out.run_quarantined, out.quarantine_reason = True, str(e)
    _flag_member_invites(out)
    return out


def _map_users(out, step, rows, records, prov, tenant_id, app_id) -> None:
    seen: set[str] = set()
    for record in records:
        try:
            f = _fields("User", step, rows, record)
            user = User(
                tenant_id=tenant_id, app_id=app_id, raw=copy.deepcopy(record), provenance=prov, **f
            )
        except (TransformError, ValidationError):
            out.quarantined["User"] += 1
            continue
        if user.source_user_id in seen:
            out.flags.append(
                {
                    "kind": "duplicate_source_user_id",
                    "step": step,
                    "source_user_id": user.source_user_id,
                }
            )
            continue
        seen.add(user.source_user_id)
        out.users.append(user)


def _map_usage(out, step, rows, records) -> None:
    aggregate = any(r["transform"] == "count" for r in rows)
    count_target = next((r["target"] for r in rows if r["transform"] == "count"), None)
    day_bucket = any(
        r["target"] == "period_start" and r["transform"] == "day_start_utc" for r in rows
    )
    groups: dict[tuple, int] = {}
    candidates: list[dict[str, Any]] = []
    for record in records:
        try:
            f = _fields("UsageMetric", step, rows, record)
        except TransformError:
            out.quarantined["UsageMetric"] += 1
            continue
        refs = f["user_ref"] if isinstance(f.get("user_ref"), list) else [f.get("user_ref")]
        for ref in refs:
            row = {**f, "user_ref": ref}
            if day_bucket and "period_end" not in row and row.get("period_start"):
                row["period_end"] = row["period_start"] + timedelta(days=1)
            if aggregate:
                key = tuple(sorted(row.items(), key=lambda kv: kv[0]))
                groups[key] = groups.get(key, 0) + 1
            else:
                candidates.append(row)
    if aggregate:
        candidates = [{**dict(k), count_target: n} for k, n in groups.items()]
    for row in candidates:
        try:
            out.usage.append(UsageMetric(**row))
        except ValidationError:
            out.quarantined["UsageMetric"] += 1


def _flag_member_invites(out: MappedResult) -> None:
    members = {u.email for u in out.users if u.status != UserStatus.invited and u.email}
    for u in out.users:
        if u.status == UserStatus.invited and u.email in members:
            out.flags.append({"kind": "member_also_invited", "email": u.email})
