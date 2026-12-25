"""Synchronous build-job runner: ingest → profile → verify → Approval 1 → test → Approval 2.

Every stage is a row in ``steps`` with a plain-language label. A plan that fails verification gets
one repair call, then NEEDS_REVIEW. A job whose app and spec match a READY connector reuses it
without any model call, and still needs its own token, approvals and test run.

Reads take only the database lock, so they answer while a job is working; anything that changes a
job takes that job's lock. Before plan approval the only
vendor traffic is the connection test (``/users/me`` and the caller's own membership, tagged
``connection_test``); the test run comes after plan approval. Both go through the egress guard,
with the token held in memory for this job only. A test run that would publish is then replayed
from its recordings through the fault suite (no vendor calls). FAILED and NEEDS_SPEC jobs write
``trace.json``, as do jobs a data check holds. Budgets: steps and model cost.
"""

import json
import logging
import re
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from app.approvals import count_check, parse_expected, record_approval, valid_approvals
from app.connection import check_token, connection_profile
from app.hold import hold_reasons
from app.people import invitation_steps, member_steps
from app.plan_gaps import plan_gaps
from app.progress import watch_reads
from app.sample_calendly import SAMPLE_KEY, sample_vendor_client
from app.states import TERMINAL, JobState, check_transition
from app.tokens import InvalidTokenFormat, TokenStore
from builder.discover import APPS_FILE, NEEDS_SPEC_MESSAGE, NeedsSpec, discover
from builder.extract import Extraction, ExtractionError, InvalidPlan, extract, repair
from builder.render import RenderError, connector_hash, render
from builder.retrieve import RetrievalError, retrieve
from builder.shapes import build_shapes
from builder.spec_index import SpecError, SpecIndex
from builder.verify import verify
from ce_runtime.client import Client
from ce_runtime.egress import EgressBlocked, EgressTransport
from ce_runtime.jsonpath import find
from ce_runtime.steps import fallback_targets, spare_mappings
from ce_runtime.transforms import TransformError, apply
from harness.assertions import JobOutcome, run_job
from harness.record import Pseudonymizer, with_page_size
from harness.suite import run_fault_suite
from model.adapter import ProviderError
from schema import Coverage, EntityResult, TokenRole, stable_id

log = logging.getLogger("app.orchestrator")
S = JobState
CONNECTOR_VERSION = "v1"
SEEDED = "connector_seeded"  # a record holding a seeded connector, not a build
DEFAULT_TENANT = "default"
HAND_CHECKED = "engineer-corrected"
BACKUP_PROFILES = {
    "calendly": Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "calendly_profile.json"
}
MAX_CONNECTION_TESTS = 5  # per job; connection tests don't count toward the step budget
HELD_FAULT_MESSAGE = (
    "One of our safety tests failed, so an engineer will check this before it goes live."
)


# --- errors ------------------------------------------------------------------------------


class OrchestratorError(Exception):
    status = 400
    code = "validation_error"

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message, self.details = message, details or {}


class NotFound(OrchestratorError):
    status, code = 404, "not_found"


class NoTrace(OrchestratorError):
    status, code = 404, "no_trace"


class NotReady(OrchestratorError):
    status, code = 409, "not_ready"


class HashMismatch(OrchestratorError):
    status, code = 409, "hash_mismatch"


class BadRequest(OrchestratorError):
    status, code = 422, "validation_error"


class TokenFormatError(OrchestratorError):
    status, code = 422, "token_invalid_format"


class CountMismatch(OrchestratorError):
    status, code = 422, "count_mismatch"


class SampleTakesNoKey(OrchestratorError):
    status, code = 409, "sample_run"


class TooManyConnectionTests(OrchestratorError):
    status, code = 429, "too_many_connection_tests"


class BudgetExceeded(Exception):
    def __init__(self, budget: str, details: dict[str, Any]) -> None:
        super().__init__(budget)
        self.budget, self.details = budget, details


# --- dependencies ------------------------------------------------------------------------


VendorClientFactory = Callable[[str, str, Path], Client]


def recording_vendor_client(base_url: str, token: str, job_dir: Path) -> Client:
    """Production: live calls through the egress guard, recorded with aliases for replay."""
    alias = Pseudonymizer()
    return Client.for_vendor(
        base_url,
        token=token,
        mode="record",
        recordings_dir=job_dir / "recordings",
        scrub=alias,
        scrub_request=alias,
    )


@dataclass
class Deps:
    docs_client: httpx.Client
    vendor_client: VendorClientFactory
    data_dir: Path
    window: tuple[str, str] | None = None
    clock: Callable[[], float] = time.time
    sleep: Callable[[float], None] = time.sleep
    rng: Any = None
    max_steps: int = 20
    max_cost_usd: float = 1.50
    # Hand-checked profiles by app id, used only when the model can't give a usable plan.
    backup_profiles: dict[str, Path] = field(default_factory=dict)
    # Extra tries, shared by a failing provider and a plan that fails the profile checks.
    model_retries: int = 0


# --- plain-language copy -----------------------------------------------------------------

STATE_COPY: dict[JobState, tuple[str, str]] = {
    S.NEW: ("Starting a new build for {app}.", "Wait a moment."),
    S.INGESTING: ("Looking for {app}'s API description.", "Wait while we read it."),
    S.PROFILING: ("Working out how to read people and activity from {app}.", "Wait a moment."),
    S.VERIFYING: ("Checking the plan against {app}'s API description.", "Wait a moment."),
    S.AWAITING_PLAN_APPROVAL: (
        "The plan is ready for you to review.",
        "Review the plan and approve it to start a test run.",
    ),
    S.TESTING: ("Running a small test against {app}.", "Wait for the test to finish."),
    S.AWAITING_RESULTS_APPROVAL: ("The test run finished.", "Check the results and approve them."),
    S.READY: ("Your {app} connector is live.", "None needed."),
    S.NEEDS_SPEC: (NEEDS_SPEC_MESSAGE, "Nothing for you to do; we will follow up."),
    S.FAILED: ("The build stopped.", "A CloudEagle engineer will look at it."),
    S.PAUSED_AUTH: ("We need a working token to continue.", "Add a token to continue."),
    S.PAUSED_PERMISSION: (
        "The token can't read everything we need.",
        "Add a token from an admin account to continue.",
    ),
    S.NEEDS_REVIEW: (
        "The plan for {app} didn't pass our checks, so nothing was read.",
        "A CloudEagle engineer will review it.",
    ),
    S.HELD_FOR_REVIEW: (
        "Some test checks didn't pass, so nothing was published.",
        "A CloudEagle engineer will review it.",
    ),
}
SAMPLE_READY = "Your {app} sample run is finished."
FAIL_COPY = {
    "budget_exceeded:cost": "This build used more than its $1.50 limit, so we stopped it.",
    "budget_exceeded:steps": "This build took more steps than allowed, so we stopped it.",
    "test_failed": "The test run against {app} failed, so nothing was published.",
    "profiling_failed": "We couldn't work out how to read people from {app}.",
    "plan_rejected": "You rejected the plan, so nothing was read from {app}.",
    "results_rejected": "You rejected the test results, so nothing was published.",
}
LABELS = {
    "ingest": "Finding {app}'s API description",
    "profiling": "Working out how to read people and activity",
    "verifying": "Checking the plan against the API description",
    "repairing": "Fixing the parts of the plan that didn't pass",
    "reusing": "Using the approved {display} connector",
    "backup": "Using a {display} connector we checked by hand earlier",
    "rendering": "Preparing the connector",
    "connection_test": "Checking the token with {app}",
    "testing": "Running a small test against {app}",
    "fault_suite": "Checking how the connector copes when {app} misbehaves",
    "publishing": "Publishing the results",
}


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _iso(value: Any) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def _app_id(app_name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", app_name.lower()).strip("-") or "app"


def _display_name(app_name: str) -> str:
    """The app's proper name from ``configs/apps.json``, else as the admin typed it."""
    apps = json.loads(APPS_FILE.read_text()) if APPS_FILE.exists() else {}
    return apps.get(app_name.strip().lower(), {}).get("name", app_name)


def _backup_notice(app_name: str) -> str:
    return (
        "Our AI service couldn't write a complete plan just now, so this uses a"
        f" {_display_name(app_name)} connector we checked by hand earlier"
    )


def _reuse_notice(app_name: str) -> str:
    return LABELS["reusing"].format(display=_display_name(app_name))


def _usage_summary(profile: dict[str, Any], out: JobOutcome) -> dict[str, Any]:
    """Totals of the mapped usage metrics. Unknown (nothing readable) is None, never 0."""
    assert out.mapped is not None
    rows = out.mapped.usage
    steps = {r["step"] for r in profile["mappings"].get("UsageMetric", [])}
    steps -= spare_mappings(profile, "UsageMetric")
    owners = fallback_targets(profile)
    readable = bool(steps)
    for step in steps:
        label = out.entity_results.get(step)
        fallback = next((f for f, owner in owners.items() if owner == step), None)
        if label in (None, EntityResult.forbidden, EntityResult.failed):
            label = out.entity_results.get(fallback) if fallback else label
        if label in (None, EntityResult.forbidden, EntityResult.failed):
            readable = False
    if not readable:
        return dict.fromkeys(
            ("metrics", "people", "total", "is_proxy", "period_start", "period_end")
        )
    return {
        "metrics": len(rows),
        "people": len({m.user_ref for m in rows}),
        "total": sum(m.value for m in rows),
        "is_proxy": any(m.is_proxy for m in rows) if rows else None,
        "period_start": min((m.period_start for m in rows), default=None),
        "period_end": max((m.period_end for m in rows), default=None),
    }


def _mask(value: Any) -> Any:
    if isinstance(value, str) and "@" in value:
        local, _, domain = value.partition("@")
        return f"{local[:1]}…@{domain}"
    return value


def _humanize(step_id: str) -> str:
    return step_id.replace("_", " ").capitalize()


def _egress(client: Client) -> EgressTransport | None:
    t: Any = client.transport
    while t is not None and not isinstance(t, EgressTransport):
        t = getattr(t, "inner", None)
    return t


def _tag(client: Client, tag: str) -> None:
    if hasattr(client.transport, "tag"):
        client.transport.tag = tag  # type: ignore[union-attr]


def _join(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


# --- orchestrator -----------------------------------------------------------------------


def _locked(fn):
    """Database access only: held briefly, never across model or vendor calls."""

    def wrapper(self, *args, **kwargs):
        with self._db:
            return fn(self, *args, **kwargs)

    wrapper.__name__, wrapper.__doc__ = fn.__name__, fn.__doc__
    return wrapper


def _per_job(fn):
    """One change to a job at a time; reads and other jobs carry on."""

    def wrapper(self, job_id, *args, **kwargs):
        with self._db:
            lock = self._job_locks.setdefault(job_id, threading.RLock())
        with lock:
            return fn(self, job_id, *args, **kwargs)

    wrapper.__name__, wrapper.__doc__ = fn.__name__, fn.__doc__
    return wrapper


class Orchestrator:
    def __init__(self, conn: sqlite3.Connection, deps: Deps, tokens: TokenStore) -> None:
        self.conn, self.deps, self.tokens = conn, deps, tokens
        self._db = threading.RLock()
        self._job_locks: dict[str, threading.RLock] = {}
        self._check_locks: dict[str, threading.Lock] = {}

    # --- rows --------------------------------------------------------------------------

    @_locked
    def _row(self, job_id: str) -> sqlite3.Row:
        row = self.conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            raise NotFound("We couldn't find that build.")
        return row

    @_locked
    def _update(self, job_id: str, **fields: Any) -> None:
        cols = ", ".join(f"{k} = ?" for k in fields)
        with self.conn:
            self.conn.execute(
                f"UPDATE jobs SET {cols}, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now')"
                " WHERE id = ?",
                (*fields.values(), job_id),
            )

    def _config(self, job_id: str) -> dict[str, Any] | None:
        raw = self._row(job_id)["config_json"]
        return json.loads(raw) if raw else None

    def _token(self, row: sqlite3.Row) -> str | None:
        """The job's key. A sample job's isn't a secret, so a restart just puts it back."""
        token = self.tokens.get(row["id"])
        if token is None and row["sample"]:
            token = SAMPLE_KEY
            self.tokens.put(row["id"], token)
        return token

    def _vendor_client(self, row: sqlite3.Row) -> VendorClientFactory:
        """Chosen by the job's stored flag, never by what its key looks like."""
        return sample_vendor_client if row["sample"] else self.deps.vendor_client

    def _job_dir(self, job_id: str) -> Path:
        return self.deps.data_dir / "jobs" / job_id

    @_locked
    def _transition(
        self,
        job_id: str,
        target: JobState,
        message: str | None = None,
        next_step: str | None = None,
        **fields: Any,
    ) -> None:
        row = self._row(job_id)
        check_transition(row["state"], target)
        default_msg, default_next = STATE_COPY[target]
        self._update(
            job_id,
            state=target.value,
            message=(message or default_msg).format(app=row["app_name"]),
            next_step=next_step or default_next,
            **fields,
        )
        log.info(json.dumps({"event": "job_state", "job_id": job_id, "state": target.value}))
        if target in TERMINAL or target == S.NEEDS_REVIEW:
            self.tokens.drop(job_id)

    @contextmanager
    def _step(self, job_id: str, name: str) -> Iterator[dict[str, Any]]:
        app = self._row(job_id)["app_name"]
        detail: dict[str, Any] = {"label": LABELS[name].format(app=app, display=_display_name(app))}
        with self._db:
            (count,) = self.conn.execute(
                "SELECT count(*) FROM steps WHERE job_id = ?", (job_id,)
            ).fetchone()
            (budgeted,) = self.conn.execute(
                "SELECT count(*) FROM steps WHERE job_id = ? AND name != 'connection_test'",
                (job_id,),
            ).fetchone()
            if name != "connection_test" and budgeted >= self.deps.max_steps:
                raise BudgetExceeded("steps", {"limit_steps": self.deps.max_steps})
            with self.conn:
                cur = self.conn.execute(
                    "INSERT INTO steps (job_id, seq, name, status, detail_json)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (job_id, count + 1, name, "started", json.dumps(detail)),
                )
            step_id = cur.lastrowid
        status = "done"
        try:
            yield detail
            status = detail.pop("_status", "done")
        except BaseException:
            status = "failed"
            raise
        finally:
            with self._db, self.conn:
                self.conn.execute(
                    "UPDATE steps SET status = ?, detail_json = ?,"
                    " ended_at = strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id = ?",
                    (status, json.dumps(detail), step_id),
                )

    @_locked
    def _steps(self, job_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM steps WHERE job_id = ? ORDER BY seq", (job_id,)
        ).fetchall()
        return [
            {
                "seq": r["seq"],
                "name": r["name"],
                "status": r["status"],
                "label": json.loads(r["detail_json"] or "{}").get("label"),
                "started_at": r["started_at"],
                "ended_at": r["ended_at"],
            }
            for r in rows
        ]

    @_locked
    def _requests(self, job_id: str) -> list[dict[str, Any]]:
        """Vendor requests: every connection test, then the latest test run, each with a tag."""
        rows = self.conn.execute(
            "SELECT name, seq, started_at, detail_json FROM steps WHERE job_id = ?"
            " AND name IN ('connection_test', 'testing') ORDER BY seq",
            (job_id,),
        ).fetchall()
        last_test = max((r["seq"] for r in rows if r["name"] == "testing"), default=None)
        out = []
        for r in rows:
            if r["name"] == "testing" and r["seq"] != last_test:
                continue
            for q in json.loads(r["detail_json"]).get("requests", []):
                out.append({"at": r["started_at"], **q})
        return out

    def _usage(self, job_id: str) -> dict[str, Any]:
        r = self._row(job_id)
        return {
            "input_tokens": r["model_input_tokens"],
            "output_tokens": r["model_output_tokens"],
            "cost_usd": r["cost_usd"],
        }

    # --- failure and trace --------------------------------------------------------------

    def _fail(self, job_id: str, reason: str, failure: dict[str, Any]) -> None:
        key = f"{reason}:{failure['budget']}" if reason == "budget_exceeded" else reason
        self._transition(
            job_id,
            S.FAILED,
            message=FAIL_COPY.get(key, STATE_COPY[S.FAILED][0]),
            next_step=(
                "Start a new build when you're ready."
                if reason.endswith("_rejected")
                else "A CloudEagle engineer will look at it using the saved trace."
            ),
            state_reason=reason,
            failure_json=json.dumps(failure),
        )
        self._write_trace(job_id)

    def _write_trace(self, job_id: str) -> None:
        row = self._row(job_id)
        trace = {
            "job_id": job_id,
            "sample": bool(row["sample"]),
            "state": row["state"],
            "reason": row["state_reason"],
            "steps": self._steps(job_id),
            "requests": [q["technical"] for q in self._requests(job_id)],
            "failure": json.loads(row["failure_json"] or "null"),
            "config": self._config(job_id),
            "model_usage": self._usage(job_id),
        }
        path = self.deps.data_dir / "traces" / f"{job_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(trace, indent=2) + "\n")

    # --- public: build -------------------------------------------------------------------

    @_locked
    def create_job(
        self,
        app_name: str,
        docs_url: str | None,
        tenant_id: str = DEFAULT_TENANT,
        sample: bool = False,
    ) -> str:
        """A ``sample`` job is always for Calendly, whatever else was asked for."""
        if sample:
            app_name, docs_url = "Calendly", None
        if not app_name or not app_name.strip():
            raise BadRequest("Name the app to connect.")
        job_id = "job_" + uuid.uuid4().hex[:12]
        msg, nxt = STATE_COPY[S.NEW]
        with self.conn:
            self.conn.execute(
                "INSERT INTO jobs (id, tenant_id, app_name, docs_url, state, message, next_step,"
                " sample, token_status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    job_id,
                    tenant_id,
                    app_name.strip(),
                    docs_url,
                    S.NEW.value,
                    msg.format(app=app_name),
                    nxt,
                    int(sample),
                    "connected" if sample else "missing",
                ),
            )
        if sample:
            self.tokens.put(job_id, SAMPLE_KEY)
        self._transition(job_id, S.INGESTING)
        return job_id

    @_per_job
    def build(self, job_id: str) -> None:
        row = self._row(job_id)
        try:
            with self._step(job_id, "ingest") as d:
                try:
                    found = discover(row["docs_url"] or row["app_name"], self.deps.docs_client)
                except httpx.HTTPError:
                    found = NeedsSpec(tried=[])
                d["tried"] = len(found.tried)
            if isinstance(found, NeedsSpec):
                self._transition(job_id, S.NEEDS_SPEC, state_reason="no_spec_found")
                self._update(job_id, failure_json=json.dumps({"tried": found.tried}))
                self._write_trace(job_id)
                return
            self._update(job_id, spec_hash=found.sha256)
            self._transition(job_id, S.PROFILING)
            connector = (
                None  # a sample run always shows the AI step
                if row["sample"]
                else self._approved_connector(
                    _app_id(row["app_name"]), found.sha256, row["tenant_id"]
                )
            )
            if connector is not None:
                self._reuse(job_id, connector)
                return
            index = SpecIndex(found.spec)
            try:
                with self._step(job_id, "profiling") as d:
                    shapes = build_shapes(retrieve(index))
                    extraction = self._extract(shapes, index)
                    self._spend(job_id, extraction, d)
                    if gaps := plan_gaps(extraction.profile, shapes["base_url"]):
                        raise ExtractionError("unusable plan: " + "; ".join(gaps))
            except ExtractionError as e:
                if not self._use_backup(job_id, index, str(e)):
                    raise
                return
            self._transition(job_id, S.VERIFYING)
            failed = self._verify_step(job_id, extraction)
            repair_note: dict[str, Any] | None = None
            if failed:
                with self._step(job_id, "repairing") as d:
                    try:
                        repaired = repair(shapes, extraction.profile, failed, index)
                    except ExtractionError as e:
                        d["_status"] = "failed"
                        repair_note = {"error": str(e)}
                    else:
                        self._spend(job_id, repaired, d)
                        repair_note = {"rejected": repaired.rejected}
                        extraction = repaired
                        if repaired.rejected:
                            d["_status"] = "failed"
                if "error" not in repair_note:
                    failed = self._verify_step(job_id, extraction)
            ver = extraction.verification
            if failed or ver is None or not ver.verified:
                if not self._use_backup(job_id, index, "the plan didn't pass our checks"):
                    self._needs_review(job_id, extraction.profile, failed, repair_note)
                return
            with self._step(job_id, "rendering"):
                rendered = render(extraction.profile)
            self._update(
                job_id,
                config_json=json.dumps(extraction.profile),
                code=rendered.code,
                content_hash="sha256:" + rendered.hash,
            )
            self._transition(job_id, S.AWAITING_PLAN_APPROVAL)
        except BudgetExceeded as e:
            self._fail(job_id, "budget_exceeded", {"budget": e.budget, **e.details})
        except (ExtractionError, RetrievalError, SpecError, RenderError) as e:
            self._fail(job_id, "profiling_failed", {"error": type(e).__name__, "message": str(e)})

    def _extract(self, shapes: dict[str, Any], index: SpecIndex) -> Extraction:
        for attempt in range(self.deps.model_retries + 1):
            try:
                return extract(shapes, index)
            except ExtractionError as e:
                busy = isinstance(e.__cause__, ProviderError)
                if not (busy or isinstance(e, InvalidPlan)) or attempt == self.deps.model_retries:
                    raise
                reason = "provider" if busy else "invalid_plan"
                log.warning(json.dumps({"event": "model_retry", "reason": reason}))
                if busy:
                    self.deps.sleep(3.0)
        raise AssertionError("unreachable")

    def _use_backup(self, job_id: str, index: SpecIndex, why: str) -> bool:
        """Plan the job from the app's hand-checked profile, if it has one that still matches the
        spec. The job shows where its plan came from and needs both approvals as usual."""
        path = self.deps.backup_profiles.get(_app_id(self._row(job_id)["app_name"]))
        if path is None or not path.exists():
            return False
        profile = json.loads(path.read_text())
        if not verify(profile, index).verified:
            return False
        rendered = render(profile)
        with self._step(job_id, "backup") as d:
            d["model_error"] = why
        if self._row(job_id)["state"] == S.PROFILING:
            self._transition(job_id, S.VERIFYING)
        self._update(
            job_id,
            config_json=json.dumps(profile),
            code=rendered.code,
            content_hash="sha256:" + rendered.hash,
            source=HAND_CHECKED,
        )
        self._transition(job_id, S.AWAITING_PLAN_APPROVAL)
        return True

    def _spend(self, job_id: str, extraction: Extraction, detail: dict[str, Any]) -> None:
        u = extraction.usage
        r = self._row(job_id)
        cost = r["cost_usd"] + u.cost_usd
        self._update(
            job_id,
            model_input_tokens=r["model_input_tokens"] + u.input_tokens,
            model_output_tokens=r["model_output_tokens"] + u.output_tokens,
            cost_usd=cost,
        )
        if cost > self.deps.max_cost_usd:
            detail["_status"] = "failed"
            raise BudgetExceeded("cost", {"limit_usd": self.deps.max_cost_usd, "cost_usd": cost})

    def _verify_step(self, job_id: str, extraction: Extraction) -> list[Any]:
        with self._step(job_id, "verifying") as d:
            ver = extraction.verification
            failed = [c for c in ver.checks if not c.ok] if ver else []
            d["checks"] = len(ver.checks) if ver else 0
            if ver is None or not ver.verified or extraction.rejected:
                d["_status"] = "failed"
        return failed

    def _needs_review(
        self,
        job_id: str,
        profile: dict[str, Any],
        failed: list[Any],
        repair_note: dict[str, Any] | None,
    ) -> None:
        failure = {
            "unverified": [c.target for c in failed],
            "failed_checks": [c.__dict__ for c in failed],
            "repair": repair_note,
        }
        self._transition(
            job_id,
            S.NEEDS_REVIEW,
            state_reason="unverified_config",
            config_json=json.dumps(profile),
            failure_json=json.dumps(failure),
        )
        self._write_trace(job_id)

    @_locked
    def _approved_connector(
        self, app_id: str, spec_hash: str, tenant_id: str
    ) -> sqlite3.Row | None:
        """The newest READY connector of this app and spec, if intact: this customer's own, or one
        an engineer checked. One customer's approval never decides what another customer runs, and
        a sample run's connector is never reused."""
        rows = self.conn.execute(
            "SELECT c.config_json, c.content_hash, c.source, j.code FROM connectors c"
            " JOIN jobs j ON j.id = c.job_id"
            " WHERE c.app_id = ? AND c.spec_hash = ? AND j.state = ?"
            " AND j.sample = 0 AND (j.tenant_id = ? OR c.source = ?) ORDER BY c.id DESC",
            (app_id, spec_hash, S.READY.value, tenant_id, HAND_CHECKED),
        ).fetchall()
        for r in rows:
            digest = "sha256:" + connector_hash(json.loads(r["config_json"]), r["code"])
            if digest == r["content_hash"]:
                return r
        return None

    def _reuse(self, job_id: str, connector: sqlite3.Row) -> None:
        with self._step(job_id, "reusing") as d:
            d["content_hash"] = connector["content_hash"]
        self._transition(job_id, S.VERIFYING)  # verified when it was first approved
        self._update(
            job_id,
            config_json=connector["config_json"],
            code=connector["code"],
            content_hash=connector["content_hash"],
            source=connector["source"],
        )
        notice = _reuse_notice(self._row(job_id)["app_name"])
        self._transition(
            job_id,
            S.AWAITING_PLAN_APPROVAL,
            message=f"{notice}. The plan is ready for you to review.",
        )

    # --- public: hash and approvals -----------------------------------------------------

    @_locked
    def current_hash(self, job_id: str) -> str | None:
        row = self._row(job_id)
        if not row["config_json"] or row["code"] is None:
            return None
        return "sha256:" + connector_hash(json.loads(row["config_json"]), row["code"])

    @_locked
    def valid_approvals(self, job_id: str) -> set[str]:
        return valid_approvals(self.conn, job_id, self.current_hash(job_id))

    def _require_hash(self, job_id: str, content_hash: str) -> str:
        current = self.current_hash(job_id)
        if current is None or content_hash != current:
            raise HashMismatch(
                "The connector changed after you reviewed it. Please review it again.",
                {"current": current},
            )
        return current

    @_locked
    def plan(self, job_id: str) -> dict[str, Any]:
        row = self._row(job_id)
        profile = self._config(job_id)
        if profile is None or row["code"] is None or row["state"] in (S.NEW, S.INGESTING):
            raise NotReady("The plan isn't ready yet.")
        app = row["app_name"]
        fallback_only = fallback_targets(profile)
        user_steps = {m["step"] for m in profile["mappings"].get("User", [])}
        caps = profile["capabilities"]
        entities = []
        for s in profile["steps"]:
            if s["bind_as"] or s["id"] in fallback_only:
                continue
            if s["id"] in user_steps:
                reads = f"People in your {app} account"
            elif caps["usage_is_proxy"]:
                reads = "Used to estimate activity per person per day"
            else:
                reads = "Activity per person"
            entities.append(
                {
                    "name": s["id"],
                    "label": _humanize(s["id"]),
                    "reads": reads,
                    "technical": {"method": s["method"], "path": s["path"]},
                }
            )
        limits = []
        if caps["usage_is_proxy"]:
            limits.append(
                f"{app} doesn't report logins, so activity is estimated from other records."
            )
        if not caps["has_last_active"]:
            limits.append(f"{app} doesn't say when someone was last active.")
        labels = [e["label"].lower() for e in entities]
        names = {s["name"] for s in self._steps(job_id)}
        notice = (
            _backup_notice(app)
            if "backup" in names
            else _reuse_notice(app)
            if "reusing" in names
            else None
        )
        return {
            "content_hash": row["content_hash"],
            "notice": notice,
            "summary": f"Read your {app} {_join(labels)}. Nothing will be changed in {app}.",
            "entities": entities,
            "capabilities": caps,
            "limits": limits,
            "code_url": f"/api/jobs/{job_id}/detail#code",
        }

    @_per_job
    def approve_plan(
        self, job_id: str, decision: str, content_hash: str, reason: str | None = None
    ) -> dict[str, Any]:
        row = self._row(job_id)
        if row["state"] != S.AWAITING_PLAN_APPROVAL:
            raise NotReady("There is no plan waiting for approval.")
        current = self._require_hash(job_id, content_hash)
        if decision == "reject":
            self._fail(job_id, "plan_rejected", {"reason": reason})
            return {
                "approval_id": None,
                "kind": "plan",
                "content_hash": current,
                "job_state": S.FAILED.value,
            }
        if decision != "approve":
            raise BadRequest("decision must be approve or reject")
        approval = record_approval(self.conn, job_id, "plan", current)
        self._transition(job_id, S.TESTING)
        return {
            "approval_id": f"apr_{approval}",
            "kind": "plan",
            "content_hash": current,
            "job_state": S.TESTING.value,
        }

    # --- public: connection test ------------------------------------------------------

    def connection_test(self, job_id: str) -> dict[str, Any]:
        """Check the token with the vendor: two fixed GETs that need no plan. It takes its own
        lock, so it answers while the build is still running."""
        with self._db:
            lock = self._check_locks.setdefault(job_id, threading.Lock())
        with lock:
            return self._connection_test(job_id)

    def _connection_test(self, job_id: str) -> dict[str, Any]:
        row = self._row(job_id)
        if JobState(row["state"]) in TERMINAL or row["state"] == S.NEEDS_REVIEW:
            raise NotReady("This build has finished.")
        app = row["app_name"]
        with self._db:
            (tried,) = self.conn.execute(
                "SELECT count(*) FROM steps WHERE job_id = ? AND name = 'connection_test'",
                (job_id,),
            ).fetchone()
        if tried >= MAX_CONNECTION_TESTS:
            raise TooManyConnectionTests(
                f"You've tested the connection {MAX_CONNECTION_TESTS} times for this build, so"
                " we've stopped further tests. Continue to the plan: the test run checks the"
                " token again."
            )
        token = self._token(row)
        profile = connection_profile(_app_id(app), row["docs_url"])
        if token is None:
            return {
                "ok": False,
                "token_role": None,
                "message": "Add a token first.",
                "next_step": "Add a token to test the connection.",
                "technical": None,
            }
        if profile is None:
            return {
                "ok": False,
                "token_role": None,
                "message": f"We can't check this token against {app} before the test run.",
                "next_step": "Continue: the test run checks it.",
                "technical": None,
            }
        with self._step(job_id, "connection_test") as d:
            client = self._vendor_client(row)(
                profile["base_url"], token, self._job_dir(job_id) / "connection_test"
            )
            del token
            _tag(client, "connection_test")
            res = check_token(profile, client)
            d["requests"] = [
                {
                    "allowed": True,
                    "tag": "connection_test",
                    "reason": f"Read-only check of the token with {app}.",
                    "technical": t,
                }
                for t in res.requests
            ]
            d["outcome"] = res.outcome
            if res.token_role is None:
                d["_status"] = "failed"
        copy = {
            "admin": (
                f"Connected as an {app} admin, so the test can read everyone.",
                "Continue to review the plan.",
            ),
            "user": (
                f"Connected, but as a regular {app} user, so results will be partial.",
                "For full results, add a token from an admin account.",
            ),
            "rejected": (f"{app} didn't accept this token.", "Add a new token."),
            "unknown": (
                f"We couldn't confirm what this token can read in {app}.",
                "Try again, or continue: the test run checks it again.",
            ),
        }
        message, next_step = copy[res.outcome]
        if res.outcome == "rejected":
            self.tokens.drop(job_id)
            self._update(job_id, token_status="rejected")
        elif res.token_role is not None:
            self._update(job_id, token_status="connected", token_role=res.token_role.value)
        return {
            "ok": res.token_role is not None,
            "token_role": res.token_role.value if res.token_role else None,
            "message": message,
            "next_step": next_step,
            "technical": res.technical,
        }

    # --- public: safety demo ------------------------------------------------------------

    def safety_demo(self, job_id: str) -> dict[str, Any]:
        """Try to write to the confirmed host and report the guard's refusal. The guard is built
        in replay mode, which holds no token and has no way to the network, so even a broken
        method check could not send this."""
        row = self._row(job_id)
        profile = self._config(job_id)
        if profile is None:
            raise NotReady("The safety layer can be shown once the plan is ready.")
        path = next(
            (s["path"] for s in profile["steps"] if not s["bind_as"] and "{" not in s["path"]), "/"
        )
        url = httpx.URL(profile["base_url"].rstrip("/") + path)
        guard = EgressTransport(
            profile["base_url"], mode="replay", recordings_dir=self._job_dir(job_id) / "none"
        )
        try:
            guard.handle_request(httpx.Request("POST", url))
        except EgressBlocked as e:
            app = _display_name(row["app_name"])
            return {
                "at": _now(),
                "allowed": False,
                "sent": False,
                "reason": f"Blocked: only read requests may reach {app}.",
                "technical": {
                    "method": "POST",
                    "host": url.host,
                    "path": url.path,
                    "rule": e.reason,
                },
            }
        raise RuntimeError("the egress guard let a POST through")

    # --- public: token ------------------------------------------------------------------

    def submit_token(self, job_id: str, token: str, spawn: Callable[..., Any] | None = None) -> str:
        """Store the token. A paused job resumes its test run, via ``spawn`` when given (the API
        hands it to a background thread)."""
        with self._db:
            row = self._row(job_id)
            if row["sample"]:  # refused before anything else, so a real key is never kept
                raise SampleTakesNoKey(
                    "This is a sample run, so it doesn't need a key and we haven't kept the one"
                    " you sent. To use your own account, start a real connection."
                )
            try:
                self.tokens.validate(token)
            except InvalidTokenFormat:
                raise TokenFormatError("That doesn't look like a valid token.") from None
            if JobState(row["state"]) in TERMINAL or row["state"] == S.NEEDS_REVIEW:
                return row["token_status"]  # finished: nothing will use it, so it is not kept
            self.tokens.put(job_id, token)
            self._update(job_id, token_status="connected")
            resume = row["state"] in (S.PAUSED_AUTH, S.PAUSED_PERMISSION)
            if resume:
                self._transition(job_id, S.TESTING)
        if resume:
            if spawn is None:
                self.run_test(job_id)
            else:
                spawn(self.run_test, job_id)
        return "connected"

    # --- public: test run ---------------------------------------------------------------

    @_per_job
    def run_test(self, job_id: str) -> None:
        row = self._row(job_id)
        if row["state"] != S.TESTING:
            raise NotReady("No test run is due for this build.")
        if "plan" not in self.valid_approvals(job_id):
            raise HashMismatch(
                "The connector changed after you approved it. Please review it again."
            )
        token = self._token(row)
        if token is None:
            self._update(job_id, token_status="missing")
            self._transition(job_id, S.PAUSED_AUTH, message="We need a token to run the test.")
            return
        profile = self._config(job_id)
        assert profile is not None
        app_id = _app_id(row["app_name"])
        try:
            with self._step(job_id, "testing") as d:
                client = self._vendor_client(row)(profile["base_url"], token, self._job_dir(job_id))
                del token
                _tag(client, "test_run")
                self._update(job_id, reads_json=None, faults_json=None)
                watch_reads(
                    client,
                    with_page_size(profile),
                    lambda reads: self._update(job_id, reads_json=json.dumps(reads)),
                )
                out = run_job(
                    with_page_size(profile),
                    client,
                    window=self.deps.window,
                    clock=self.deps.clock,
                    sleep=self.deps.sleep,
                    rng=self.deps.rng,
                    tenant_id=row["tenant_id"],
                    app_id=app_id,
                    connector_version=CONNECTOR_VERSION,
                )
                exchanges = getattr(client.transport, "exchanges", [])
                d["requests"] = [
                    {
                        "allowed": True,
                        "tag": e.tag or "test_run",
                        "reason": f"Read-only request to {row['app_name']}.",
                        "technical": {"method": e.method, "path": e.path, "status": e.status},
                    }
                    for e in exchanges
                ]
                d["outcome"] = out.state
                if out.state != "PUBLISHED":
                    d["_status"] = "failed"
            faults: list[dict[str, Any]] = []
            if out.state == "PUBLISHED" and out.result is not None:
                with self._step(job_id, "fault_suite") as d:
                    egress = _egress(client)
                    faults = run_fault_suite(
                        with_page_size(profile),
                        profile["base_url"],
                        egress.recordings_dir if egress else None,
                        out,
                        list(exchanges),
                        window=out.result.window,
                        app=row["app_name"],
                        rng=self.deps.rng,
                    )
                    d["results"] = {f["name"]: f["result"] for f in faults}
                    self._update(job_id, faults_json=json.dumps(faults))
        except BudgetExceeded as e:
            self._fail(job_id, "budget_exceeded", {"budget": e.budget, **e.details})
            return
        except Exception as e:  # anything unexpected: fail with a trace, never publish
            self._fail(job_id, "test_failed", {"error": type(e).__name__, "message": str(e)})
            return
        self._after_test(job_id, profile, out, faults)

    def _after_test(
        self,
        job_id: str,
        profile: dict[str, Any],
        out: JobOutcome,
        faults: list[dict[str, Any]],
    ) -> None:
        app = self._row(job_id)["app_name"]
        if out.state == "PAUSED_AUTH":
            self.tokens.drop(job_id)
            self._update(job_id, token_status="rejected")
            self._transition(
                job_id,
                S.PAUSED_AUTH,
                message=f"{app} didn't accept the token.",
                next_step="Add a new token to continue.",
            )
            return
        if out.state == "PAUSED_PERMISSION":
            step = out.error.checkpoint.step_id if out.error and out.error.checkpoint else "data"
            self._transition(
                job_id,
                S.PAUSED_PERMISSION,
                message=f"The token can't read {_humanize(step).lower()} ({step}) in {app}.",
            )
            return
        if out.state in ("HELD_FOR_REVIEW", "QUARANTINED"):
            self._transition(
                job_id,
                S.HELD_FOR_REVIEW,
                state_reason="data_check_failed",
                failure_json=json.dumps({"outcome": out.state, "reasons": hold_reasons(out)}),
            )
            self._write_trace(job_id)
            return
        if out.state != "PUBLISHED" or out.result is None or out.mapped is None:
            err = out.error
            self._fail(
                job_id,
                "test_failed",
                {
                    "error": type(err).__name__ if err else out.state,
                    "message": str(err) if err else out.message,
                    "step": err.checkpoint.step_id if err and err.checkpoint else None,
                },
            )
            return
        failed = [f for f in faults if f["result"] == "failed"]
        if failed:  # "not_tried" does not hold the job; it stays visible in the results
            self._update(
                job_id, failure_json=json.dumps({"outcome": "fault_suite_failed", "faults": failed})
            )
            self._transition(job_id, S.HELD_FOR_REVIEW, message=HELD_FAULT_MESSAGE)
            return
        results = self._results(job_id, profile, out, faults)
        self._job_dir(job_id).mkdir(parents=True, exist_ok=True)
        (self._job_dir(job_id) / "dataset.json").write_text(
            json.dumps(
                {
                    "run_metadata": results["run_metadata"],
                    "users": [u.model_dump(mode="json") for u in out.mapped.users],
                    "usage": [m.model_dump(mode="json") for m in out.mapped.usage],
                }
            )
        )
        self._update(
            job_id,
            token_role=results["run_metadata"]["token_role"],
            results_json=json.dumps(results, default=_iso),
        )
        self._transition(job_id, S.AWAITING_RESULTS_APPROVAL)

    def _token_role(self, profile: dict[str, Any], out: JobOutcome) -> TokenRole:
        assert out.result is not None and out.mapped is not None
        user_steps = {m["step"] for m in profile["mappings"].get("User", [])}
        if any(out.entity_results.get(s) == EntityResult.forbidden for s in user_steps):
            return TokenRole.user
        me_step = next((s["id"] for s in profile["steps"] if s["bind_as"]), None)
        me = (out.result.records.get(me_step) or [None])[0] if me_step else None
        if not isinstance(me, dict):
            return TokenRole.user
        me_id = stable_id(str(me.get("uri") or me.get("id") or ""))
        for u in out.mapped.users:
            if u.source_user_id == me_id and u.role == "admin":
                return TokenRole.admin
        return TokenRole.user

    def _people(self, profile: dict[str, Any], out: JobOutcome) -> dict[str, int | None]:
        """Members and pending invitations, counted separately. Unknown stays None, never 0."""
        assert out.mapped is not None
        owners = fallback_targets(profile)
        paths = {s["id"]: s["path"] for s in profile["steps"]}

        def count(steps: list[str]) -> int | None:
            if not steps:
                return None  # this app lists no such people: unknown, not zero
            for step in steps:
                label = out.entity_results.get(step) or out.entity_results.get(owners.get(step, ""))
                if label is None or label in (EntityResult.forbidden, EntityResult.failed):
                    return None
            sources = {paths[s] for s in steps}
            sources |= {paths[f] for f, owner in owners.items() if owner in steps}
            return sum(1 for u in out.mapped.users if u.provenance.endpoint in sources)

        return {
            "members": count(member_steps(profile)),
            "pending_invitations": count(invitation_steps(profile)),
        }

    def _results(
        self,
        job_id: str,
        profile: dict[str, Any],
        out: JobOutcome,
        faults: list[dict[str, Any]],
    ) -> dict[str, Any]:
        assert out.result is not None and out.mapped is not None
        role = self._token_role(profile, out)
        coverage = out.result.coverage
        if role == TokenRole.user:
            coverage = Coverage.partial  # a non-admin token never yields full coverage
        counts: dict[str, int | None] = {}
        for step, label in out.entity_results.items():
            if label == EntityResult.verified:
                counts[step] = len(out.result.records.get(step, []))
            elif label == EntityResult.unverified:
                counts[step] = 0
            else:
                counts[step] = None
        run_metadata = {
            "app_id": _app_id(self._row(job_id)["app_name"]),
            "connector_version": CONNECTOR_VERSION,
            "token_role": role.value,
            "coverage": coverage.value,
            "entity_results": dict(out.entity_results),
        }
        mappings = [
            {
                "model": model,
                "step": r["step"],
                "target": r["target"],
                "source": r.get("source"),
                "transform": r["transform"]
                if isinstance(r["transform"], str)
                else json.dumps(r["transform"], sort_keys=True),
                "reason": r.get("reason"),
            }
            for model, rows in profile["mappings"].items()
            for r in rows
        ]
        return {
            "content_hash": self._row(job_id)["content_hash"],
            "run_metadata": run_metadata,
            "counts": counts,
            "people": self._people(profile, out),
            "usage": _usage_summary(profile, out),
            "preview": self._preview(profile, out),
            "mappings": mappings,
            "checks": [{"name": c.name, "passed": c.ok, "message": c.detail} for c in out.checks],
            "faults": faults,
        }

    def _preview(self, profile: dict[str, Any], out: JobOutcome) -> list[dict[str, Any]]:
        assert out.result is not None
        by_step: dict[str, list[dict[str, Any]]] = {}
        for r in profile["mappings"].get("User", []):
            by_step.setdefault(r["step"], []).append(r)
        preview = []
        for step, rows in by_step.items():
            records = out.result.records.get(step) or []
            sample = []
            for record in records[:3]:
                raw, mapped, reasons = {}, {}, {}
                for r in rows:
                    t = r["transform"]
                    if isinstance(t, dict) and "const" in t:
                        mapped[r["target"]] = t["const"]
                    else:
                        found = find(record, r["source"])
                        value = found[0] if found else None
                        raw[r["source"].removeprefix("$.")] = _mask(value)
                        try:
                            mapped[r["target"]] = _mask(apply(t, value))
                        except TransformError:
                            mapped[r["target"]] = None
                    if r.get("reason"):
                        reasons[r["target"]] = r["reason"]
                sample.append(
                    {
                        "raw": raw,
                        "mapped": json.loads(json.dumps(mapped, default=str)),
                        "reasons": reasons,
                    }
                )
            preview.append({"entity": step, "rows": sample})
        return preview

    @_locked
    def results(self, job_id: str) -> dict[str, Any]:
        row = self._row(job_id)
        if row["state"] not in (S.AWAITING_RESULTS_APPROVAL, S.READY) or not row["results_json"]:
            raise NotReady("The test results aren't ready yet.")
        return json.loads(row["results_json"])

    @_per_job
    def approve_results(
        self,
        job_id: str,
        decision: str,
        content_hash: str,
        expected_count: Any,
        acknowledgment: str | None,
    ) -> dict[str, Any]:
        row = self._row(job_id)
        if row["state"] != S.AWAITING_RESULTS_APPROVAL:
            raise NotReady("There are no results waiting for approval.")
        current = self._require_hash(job_id, content_hash)
        if "plan" not in self.valid_approvals(job_id):
            raise HashMismatch(
                "The connector changed after you approved it. Please review it again."
            )
        if decision == "reject":
            self._fail(job_id, "results_rejected", {})
            return {
                "approval_id": None,
                "kind": "results",
                "content_hash": current,
                "count_check": "not_checked",
                "job_state": S.FAILED.value,
            }
        if decision != "approve":
            raise BadRequest("decision must be approve or reject")
        try:
            expected = parse_expected(expected_count)
        except ValueError as e:
            raise BadRequest(f"expected_count: {e}") from None
        actual = json.loads(row["results_json"])["people"]["members"]  # members only
        check = count_check(actual, expected)
        ack = (acknowledgment or "").strip() or None
        if check == "mismatch":
            if ack is None:
                raise CountMismatch(
                    "The number of members found is far from what you expected. Tell us why to"
                    " approve anyway.",
                    {"actual": actual, "expected": expected.to_dict()},
                )
            check = "mismatch_acknowledged"
        approval = record_approval(self.conn, job_id, "results", current, expected, ack)
        try:
            with self._step(job_id, "publishing"):
                self._publish(job_id, current)
        except BudgetExceeded as e:
            self._fail(job_id, "budget_exceeded", {"budget": e.budget, **e.details})
            return {
                "approval_id": f"apr_{approval}",
                "kind": "results",
                "content_hash": current,
                "count_check": check,
                "job_state": S.FAILED.value,
            }
        self._transition(job_id, S.READY, message=SAMPLE_READY if row["sample"] else None)
        return {
            "approval_id": f"apr_{approval}",
            "kind": "results",
            "content_hash": current,
            "count_check": check,
            "job_state": S.READY.value,
        }

    def _publish(self, job_id: str, content_hash: str) -> None:
        row = self._row(job_id)
        dataset = json.loads((self._job_dir(job_id) / "dataset.json").read_text())
        out = self.deps.data_dir / "published" / f"{job_id}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        published = {**dataset, "sample": bool(row["sample"]), "content_hash": content_hash}
        out.write_text(json.dumps(published, indent=2) + "\n")
        code_path = self._job_dir(job_id) / "connector.py"
        code_path.write_text(row["code"])
        with self.conn:
            self.conn.execute(
                "INSERT INTO connectors (job_id, app_id, version, config_json, code_path,"
                " content_hash, spec_hash, source) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    job_id,
                    _app_id(row["app_name"]),
                    f"{CONNECTOR_VERSION}-{job_id}",
                    row["config_json"],
                    str(code_path),
                    content_hash,
                    row["spec_hash"],
                    row["source"],
                ),
            )

    @_locked
    def published(self, job_id: str) -> dict[str, Any] | None:
        path = self.deps.data_dir / "published" / f"{job_id}.json"
        return json.loads(path.read_text()) if path.exists() else None

    # --- public: reads ------------------------------------------------------------------

    @_locked
    def get_job(self, job_id: str) -> dict[str, Any]:
        r = self._row(job_id)
        return {
            "id": r["id"],
            "app_name": r["app_name"],
            "sample": bool(r["sample"]),
            "docs_url": r["docs_url"],
            "state": r["state"],
            "message": r["message"],
            "next_step": r["next_step"],
            "token_status": r["token_status"],
            "steps": [
                {k: step[k] for k in ("seq", "name", "label", "status")}
                for step in self._steps(job_id)
            ],
            "usage": json.loads(r["results_json"] or "{}").get("usage"),
            "reads": json.loads(r["reads_json"] or "[]"),
            "faults": json.loads(r["faults_json"] or "null"),
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
        }

    @_locked
    def tenant_of(self, job_id: str) -> str:
        return self._row(job_id)["tenant_id"]

    @_locked
    def list_jobs(self, limit: int = 50, tenant_id: str | None = None) -> list[dict[str, Any]]:
        """Newest first; ``tenant_id=None`` lists every customer's (no API route does that)."""
        rows = self.conn.execute(
            "SELECT id FROM jobs WHERE state_reason IS NOT ? AND (? IS NULL OR tenant_id = ?)"
            " ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (SEEDED, tenant_id, tenant_id, limit),
        ).fetchall()
        return [self.get_job(r["id"]) for r in rows]

    @_locked
    def detail(self, job_id: str) -> dict[str, Any]:
        row = self._row(job_id)
        steps = self._steps(job_id)
        approvals = self.conn.execute(
            "SELECT kind, content_hash, approved_at FROM approvals WHERE job_id = ? ORDER BY id",
            (job_id,),
        ).fetchall()
        failure = json.loads(row["failure_json"] or "{}")
        held = row["state"] == S.HELD_FOR_REVIEW
        return {
            "job": self.get_job(job_id),
            "hold": failure.get("reasons") if held else None,
            "source": row["source"],
            "steps": [
                {k: s[k] for k in ("seq", "name", "status", "started_at", "ended_at")}
                for s in steps
            ],
            "requests": self._requests(job_id),
            "config": self._config(job_id),
            "code": row["code"],
            "content_hash": row["content_hash"],
            "approvals": [dict(a) for a in approvals],
            "model_usage": self._usage(job_id),
        }

    @_locked
    def trace(self, job_id: str) -> dict[str, Any]:
        row = self._row(job_id)
        path = self.deps.data_dir / "traces" / f"{job_id}.json"
        traced = (S.FAILED, S.NEEDS_SPEC, S.NEEDS_REVIEW, S.HELD_FOR_REVIEW)
        if row["state"] not in traced or not path.exists():
            raise NoTrace("There is no trace for this build.")
        return json.loads(path.read_text())
