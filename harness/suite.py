"""The five-case fault suite, replayed from a job's recordings. No vendor calls: every case builds
a replay-mode egress client (no token, no network) with one injected fault.

Cases, on the first User step's actual path (``target``) or the current-user call:
- server_error_mid_page: 500 on page 2, every time → stops, publishes nothing, step failed
- forbidden: 403 on page 1 → step forbidden, coverage partial, user total unknown (not 0)
- token_rejected: 401 on the current-user call → paused for a new token
- rate_limited: 429 on page 2 once, with the reset header → waits, then publishes the same total
- repeated_cursor: page 2 repeats page 1's next link → stops instead of looping

A case is ``passed``, ``failed`` or ``not_tried`` (one page only, or the recordings don't cover
it). Not tried is never reported as passed.
"""

import random
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ce_runtime.client import Client
from ce_runtime.egress import Exchange, ReplayMiss
from ce_runtime.errors import RepeatedCursorError
from harness.assertions import JobOutcome, run_job, step_for
from harness.faults import Fault, FaultTransport

RESET_SECONDS = 7  # any value: replay never really waits


class _Clock:
    def __init__(self) -> None:
        self.now = 1_800_000_000.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


@dataclass
class _Case:
    name: str
    label: str
    expected: str
    fault: Fault
    needs_page_2: bool
    judge: Callable[[JobOutcome, _Clock], bool]


def _describe(out: JobOutcome) -> str:
    return {
        "PUBLISHED": "the run finished and would have published",
        "PAUSED_AUTH": "the run paused for a new token",
        "PAUSED_PERMISSION": "the run paused for more access",
        "FAILED_RESUMABLE": "the run stopped",
        "HELD_FOR_REVIEW": "the run was held for review",
        "QUARANTINED": "the run was set aside",
    }.get(out.state, "the run ended unexpectedly")


def _cases(
    profile: dict[str, Any], app: str, target: str, path: str, me_path: str, baseline: JobOutcome
) -> list[_Case]:
    entity = target.replace("_", " ")
    reset = profile["rate_limit"].get("reset_header") or "Retry-After"
    return [
        _Case(
            "server_error_mid_page",
            f"{app} has an error partway through the {entity} list",
            "Stop and publish nothing; the run can pick up where it stopped.",
            Fault(path, page=2, status=500),
            True,
            lambda o, _: not o.published and o.entity_results.get(target) == "failed",
        ),
        _Case(
            "forbidden",
            f"The token isn't allowed to read {entity}",
            "Mark them as not allowed, keep going with partial coverage, and show the number of"
            " people as unknown, never zero.",
            Fault(path, page=1, status=403),
            False,
            lambda o, _: (
                o.entity_results.get(target) == "forbidden"
                and o.coverage == "partial"
                and o.users_total is None
            ),
        ),
        _Case(
            "token_rejected",
            f"{app} stops accepting the token",
            "Pause and ask for a new token.",
            Fault(me_path, page=1, status=401),
            False,
            lambda o, _: not o.published and o.state == "PAUSED_AUTH",
        ),
        _Case(
            "rate_limited",
            f"{app} asks us to slow down",
            "Wait as long as asked, then finish with the same results.",
            Fault(path, page=2, status=429, headers={reset: str(RESET_SECONDS)}, times=1),
            True,
            lambda o, clock: (
                o.published
                and all(c.ok for c in o.checks)
                and o.users_total == baseline.users_total
                and any(s >= RESET_SECONDS for s in clock.sleeps)
            ),
        ),
        _Case(
            "repeated_cursor",
            f"{app} sends the same page twice",
            "Stop instead of reading the same pages forever.",
            Fault(path, page=2, repeat_cursor=True),
            True,
            lambda o, _: not o.published and isinstance(o.error, RepeatedCursorError),
        ),
    ]


def run_fault_suite(
    profile: dict[str, Any],
    base_url: str,
    recordings_dir: Path | None,
    baseline: JobOutcome,
    exchanges: list[Exchange],
    *,
    window: tuple[str, str],
    app: str = "The app",
    rng: Any = None,
    tag: str = "fault_suite",
) -> list[dict[str, Any]]:
    """Run the five cases; ``profile`` and ``window`` must be the ones the recorded run used."""
    users = [r["step"] for r in profile["mappings"].get("User", [])]
    target = next((s["id"] for s in profile["steps"] if s["id"] in users), None)
    me_step = next((s["id"] for s in profile["steps"] if s["bind_as"]), None)
    path_of: dict[str, str] = {}  # step id → the actual path it requested
    pages_of: dict[str, set[str]] = {}  # step id → distinct queries (pages) answered 2xx
    for e in exchanges:
        step = step_for(profile, e)
        if step is not None and 200 <= e.status < 300:
            path_of.setdefault(step["id"], e.path)
            pages_of.setdefault(step["id"], set()).add(e.query)
    missing = None
    if recordings_dir is None:
        missing = "There were no saved responses to replay, so this case couldn't be tried."
    elif target not in path_of or me_step not in path_of:
        missing = "The test run didn't read enough to try this case."
    path, me_path = path_of.get(target or "", ""), path_of.get(me_step or "", "")
    pages = len(pages_of.get(target or "", ()))

    results = []
    for case in _cases(profile, app, target or "people", path, me_path, baseline):
        technical = {
            "path": case.fault.path,
            "page": case.fault.page,
            "status": case.fault.status or 200,
        }
        entry = {"name": case.name, "label": case.label, "expected": case.expected}
        if missing:
            results.append(
                {**entry, "result": "not_tried", "message": missing, "technical": technical}
            )
            continue
        if case.needs_page_2 and pages < 2:
            results.append(
                {
                    **entry,
                    "result": "not_tried",
                    "message": f"Only one page of {target.replace('_', ' ')} came back, so this"
                    " case couldn't be tried.",
                    "technical": technical,
                }
            )
            continue
        egress = Client.for_vendor(base_url, mode="replay", recordings_dir=recordings_dir).egress
        assert egress is not None
        egress.tag = tag
        client = Client(base_url, transport=FaultTransport(egress, [case.fault]))
        clock = _Clock()
        out = run_job(
            profile,
            client,
            window=window,
            clock=clock,
            sleep=clock.sleep,
            rng=rng or random.Random(0),
        )
        if isinstance(out.error, ReplayMiss):
            result, message = "not_tried", "The saved responses didn't cover this case."
        elif case.judge(out, clock):
            result, message = "passed", "Handled as expected."
        else:
            result, message = "failed", f"Not as expected: {_describe(out)}."
        results.append({**entry, "result": result, "message": message, "technical": technical})
    return results
