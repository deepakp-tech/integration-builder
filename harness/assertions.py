"""Replay assertions, computed from what the vendor actually sent (the egress exchange log).

- provenance: every output ID and email appears in a recorded body
- pagination: every next-page link the vendor returned was requested
- counts: records out = records seen in bodies, minus documented filters
- entity_results: each entity's verified / unverified / forbidden / failed matches the recordings

``run_job`` runs a profile, maps the records, runs the checks and decides the run state. It never
turns unknown into zero: a forbidden or failed user entity makes the user total ``None``.
"""

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from ce_runtime.client import Client
from ce_runtime.egress import Exchange, canonical_query
from ce_runtime.errors import AuthError, CERuntimeError, ForbiddenError
from ce_runtime.jsonpath import find
from ce_runtime.mappings import MappedResult, map_records
from ce_runtime.steps import RunResult, fallback_targets, run, spare_mappings
from schema import EntityResult

_PARAM = re.compile(r"\\\{[A-Za-z_][A-Za-z0-9_]*\\\}")
DOCUMENTED_FILTERS = ("duplicate_source_user_id",)


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""  # may quote record values: keep it out of reports and traces
    entities: tuple[str, ...] = ()  # step ids (or "people"/"usage") the failure is about


@dataclass
class JobOutcome:
    state: str
    published: bool
    entity_results: dict[str, str]
    coverage: str | None
    message: str
    users_total: int | None
    result: RunResult | None = None
    mapped: MappedResult | None = None
    error: CERuntimeError | None = None
    checks: list[Check] = field(default_factory=list)


# --- matching exchanges to steps ------------------------------------------------------


def _path_regex(template: str) -> re.Pattern:
    return re.compile(_PARAM.sub("[^/]+", re.escape(template)))


def step_for(profile: dict[str, Any], exchange: Exchange) -> dict[str, Any] | None:
    """The step that made this request: same path shape, most of its parameters present."""
    keys = {k for k, _ in _pairs(exchange.query)}
    best, best_score = None, -1
    for step in profile["steps"]:
        if not _path_regex(step["path"]).fullmatch(exchange.path):
            continue
        score = len(set(step["params"]) & keys)
        if score > best_score:
            best, best_score = step, score
    return best


def _pairs(query: str) -> list[tuple[str, str]]:
    from urllib.parse import parse_qsl

    return parse_qsl(query, keep_blank_values=True)


def _latest_ok(exchanges: Iterable[Exchange]) -> list[Exchange]:
    """One exchange per URL (the last one), so retries are not counted twice."""
    by_url: dict[tuple[str, str], Exchange] = {}
    for e in exchanges:
        by_url[(e.path, e.query)] = e
    return [e for e in by_url.values() if e.status == 200 and e.body is not None]


def _about(problems: list[str]) -> tuple[str, ...]:
    """The subjects of "<subject>: <what>" problems."""
    names = [p.split(":", 1)[0] for p in problems if ":" in p]
    return tuple(dict.fromkeys("people" if n == "users" else n for n in names))


# --- checks ------------------------------------------------------------------------------


def check_provenance(mapped: MappedResult, exchanges: list[Exchange]) -> Check:
    text = "\n".join(
        json.dumps(e.body, ensure_ascii=False) for e in exchanges if e.body is not None
    ).lower()
    missing: list[str] = []
    about: list[str] = []
    for u in mapped.users:
        if u.source_user_id.lower() not in text:
            missing.append(f"source_user_id {u.source_user_id}")
        if u.email and u.email.lower() not in text:
            missing.append(f"email {u.email}")
    if missing:
        about.append("people")
    for m in mapped.usage:
        if m.user_ref.lower() not in text:
            missing.append(f"user_ref {m.user_ref}")
            about.append("usage")
    return Check(
        "provenance",
        not missing,
        "; ".join(missing) or "every ID and email recorded",
        tuple(dict.fromkeys(about)),
    )


def check_pagination(profile: dict[str, Any], exchanges: list[Exchange]) -> Check:
    next_path = profile["pagination"]["next"]
    requested = {(e.path, e.query) for e in exchanges}
    unfollowed: list[str] = []
    about: list[str] = []
    for e in _latest_ok(exchanges):
        step = step_for(profile, e)
        if step is None or not step["paginate"]:
            continue
        found = find(e.body, next_path)
        if not found or not found[0]:
            continue
        link = urlsplit(str(found[0]))
        if (link.path, canonical_query(link.query)) not in requested:
            unfollowed.append(f"{link.path}?{link.query}")
            about.append(step["id"])
    return Check(
        "pagination",
        not unfollowed,
        "; ".join(unfollowed) or "every next page was followed",
        tuple(dict.fromkeys(about)),
    )


def _seen(profile: dict[str, Any], exchanges: list[Exchange]) -> dict[str, list[Any]]:
    seen: dict[str, list[Any]] = {}
    for e in _latest_ok(exchanges):
        step = step_for(profile, e)
        if step is not None and not step["bind_as"]:
            seen.setdefault(step["id"], []).extend(find(e.body, step["extract"]))
    return seen


def check_counts(
    profile: dict[str, Any], result: RunResult, mapped: MappedResult, exchanges: list[Exchange]
) -> Check:
    problems: list[str] = []
    seen = _seen(profile, exchanges)
    binding = {s["id"] for s in profile["steps"] if s["bind_as"]}
    for step_id, records in result.records.items():
        if step_id in binding:
            continue
        n = len(seen.get(step_id, []))
        if n != len(records):
            problems.append(f"{step_id}: {n} seen in bodies, {len(records)} kept by the run")
    if mapped.run_quarantined:
        problems.append("run quarantined: mapped counts are not comparable")
        return Check("counts", False, "; ".join(problems), _about(problems))

    def sources(model: str) -> list[str]:
        out = []
        spare = spare_mappings(profile, model)
        for step in dict.fromkeys(r["step"] for r in profile["mappings"].get(model, [])):
            if step in spare:
                continue
            src = step if step in result.records else result.fallbacks.get(step)
            if src in result.records:
                out.append(src)
        return out

    user_seen = sum(len(result.records[s]) for s in sources("User"))
    filtered = sum(1 for f in mapped.flags if f["kind"] in DOCUMENTED_FILTERS)
    user_out = len(mapped.users) + mapped.quarantined["User"] + filtered
    if user_out != user_seen:
        problems.append(
            f"users: {user_seen} seen, {len(mapped.users)} out + "
            f"{mapped.quarantined['User']} quarantined + {filtered} filtered"
        )

    usage_rows = profile["mappings"].get("UsageMetric", [])
    ref_row = next((r for r in usage_rows if r["target"] == "user_ref"), None)
    if ref_row is not None:
        refs = sum(
            len(find(rec, ref_row["source"]))
            for s in sources("UsageMetric")
            for rec in result.records[s]
        )
        aggregate = any(r["transform"] == "count" for r in usage_rows)
        out = sum(int(m.value) for m in mapped.usage) if aggregate else len(mapped.usage)
        quarantined = mapped.quarantined["UsageMetric"]
        if (quarantined == 0 and out != refs) or out > refs:
            problems.append(f"usage: {refs} user refs seen, {out} counted")
    return Check(
        "counts",
        not problems,
        "; ".join(problems) or "records out = seen - filters",
        _about(problems),
    )


def check_entity_results(
    profile: dict[str, Any], entity_results: dict[str, str], exchanges: list[Exchange]
) -> Check:
    by_step: dict[str, list[Exchange]] = {}
    for e in exchanges:
        step = step_for(profile, e)
        if step is not None:
            by_step.setdefault(step["id"], []).append(e)
    steps = {s["id"]: s for s in profile["steps"]}
    problems: list[str] = []
    for step_id, label in entity_results.items():
        mine = by_step.get(step_id, [])
        statuses = [e.status for e in mine]
        found = sum(len(find(e.body, steps[step_id]["extract"])) for e in _latest_ok(mine))
        if label == EntityResult.forbidden and 403 not in statuses:
            problems.append(f"{step_id}: forbidden but no 403 recorded")
        elif label == EntityResult.verified and found == 0:
            problems.append(f"{step_id}: verified but no records recorded")
        elif label == EntityResult.unverified and (found > 0 or 403 in statuses or not mine):
            problems.append(f"{step_id}: unverified but the recordings disagree")
        elif label == EntityResult.failed and not mine:
            problems.append(f"{step_id}: failed but never requested")
    return Check(
        "entity_results",
        not problems,
        "; ".join(problems) or "labels match recordings",
        _about(problems),
    )


def check_all(
    profile: dict[str, Any], result: RunResult, mapped: MappedResult, exchanges: list[Exchange]
) -> list[Check]:
    labels = {k: str(v) for k, v in result.entity_results.items()}
    return [
        check_provenance(mapped, exchanges),
        check_pagination(profile, exchanges),
        check_counts(profile, result, mapped, exchanges),
        check_entity_results(profile, labels, exchanges),
    ]


# --- run outcome -------------------------------------------------------------------------


def _permission(profile: dict[str, Any], step_id: str) -> str:
    scopes = profile["auth"]["required_scopes"]
    step = next(s for s in profile["steps"] if s["id"] == step_id)
    needed = ", ".join(scopes) if scopes else f"access to {step['path']}"
    return f"Could not read {step_id}: the token lacks permission ({needed})."


def _users_total(
    profile: dict[str, Any], labels: dict[str, str], mapped: MappedResult
) -> int | None:
    owners = fallback_targets(profile)
    for step in dict.fromkeys(r["step"] for r in profile["mappings"].get("User", [])):
        label = labels.get(step) or labels.get(owners.get(step, ""))
        if label is None or label in (EntityResult.forbidden, EntityResult.failed):
            return None
    return len(mapped.users)


def run_job(
    profile: dict[str, Any],
    client: Client,
    *,
    tenant_id: str = "harness",
    app_id: str = "harness",
    connector_version: str = "harness",
    **run_kwargs: Any,
) -> JobOutcome:
    exchanges: list[Exchange] = getattr(client.transport, "exchanges", [])
    try:
        result = run(profile, client, **run_kwargs)
    except CERuntimeError as e:
        cp = e.checkpoint
        labels = dict(cp.entity_results) if cp else {}
        if cp is not None:
            labels[cp.step_id] = EntityResult.failed.value
        if isinstance(e, AuthError):
            state, message = "PAUSED_AUTH", "The token was rejected; reconnect to continue."
        elif isinstance(e, ForbiddenError) and cp is not None:
            state, message = "PAUSED_PERMISSION", _permission(profile, cp.step_id)
        else:
            step = cp.step_id if cp else "run"
            state, message = "FAILED_RESUMABLE", f"{step} failed: {e}"
        return JobOutcome(
            state=state,
            published=False,
            entity_results=labels,
            coverage=cp.coverage if cp else None,
            message=message,
            users_total=None,
            error=e,
        )
    mapped = map_records(
        profile, result, tenant_id=tenant_id, app_id=app_id, connector_version=connector_version
    )
    labels = {k: str(v) for k, v in result.entity_results.items()}
    checks = check_all(profile, result, mapped, exchanges)
    users_total = _users_total(profile, labels, mapped)
    notes = [_permission(profile, s) for s, v in labels.items() if v == EntityResult.forbidden]
    notes.append(f"{users_total} users" if users_total is not None else "User total unknown.")
    if mapped.run_quarantined:
        state = "QUARANTINED"
        notes.append(mapped.quarantine_reason or "")
    elif not all(c.ok for c in checks):
        state = "HELD_FOR_REVIEW"
        notes.extend(f"{c.name}: {c.detail}" for c in checks if not c.ok)
    else:
        state = "PUBLISHED"
    return JobOutcome(
        state=state,
        published=state == "PUBLISHED",
        entity_results=labels,
        coverage=result.coverage.value,
        message=" ".join(n for n in notes if n),
        users_total=users_total,
        result=result,
        mapped=mapped,
        checks=checks,
    )
