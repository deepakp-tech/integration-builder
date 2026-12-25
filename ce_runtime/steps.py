"""Runs a profile's steps in order: bindings, paging, 403 fallbacks and resumable checkpoints.

A step named as another step's ``on_403`` fallback is fallback-only: it is skipped in normal
execution and runs only when its owner gets a 403, which makes the run's coverage partial.
"""

import random
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from ce_runtime.client import Client
from ce_runtime.errors import (
    Breaker,
    CERuntimeError,
    ForbiddenError,
    MissingBindingError,
    RateState,
)
from ce_runtime.jsonpath import find
from ce_runtime.paginate import paginate
from schema import Coverage, EntityResult, stable_id

_TEMPLATE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)\}")
_ISO = "%Y-%m-%dT%H:%M:%SZ"


@dataclass
class Checkpoint:
    """Where a run stopped. Holds no tokens, headers or hosts: the cursor is path + query only."""

    step_id: str
    cursor: str | None
    records: dict[str, list[Any]]
    entity_results: dict[str, str] = field(default_factory=dict)
    coverage: str = Coverage.full.value
    fallbacks: dict[str, str] = field(default_factory=dict)
    window: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Checkpoint":
        return cls(**data)


@dataclass
class RunResult:
    run_id: str
    records: dict[str, list[Any]]
    entity_results: dict[str, EntityResult]
    coverage: Coverage
    fallbacks: dict[str, str]
    window: tuple[str, str]


def fallback_targets(profile: dict[str, Any]) -> dict[str, str]:
    """Map each fallback-only step id to the step whose 403 triggers it."""
    out: dict[str, str] = {}
    for step in profile["steps"]:
        on_403 = step["on_403"]
        if isinstance(on_403, dict):
            out[on_403["fallback"]] = step["id"]
    return out


def spare_mappings(profile: dict[str, Any], model: str) -> set[str]:
    """Fallback steps whose own ``model`` mappings must be ignored, because the step they stand in
    for is mapped too. That step's mappings already cover whichever of the two was read, so using
    both would count the same records twice."""
    mapped = {r["step"] for r in profile["mappings"].get(model, [])}
    owners = fallback_targets(profile)
    return {step for step in mapped if owners.get(step) in mapped}


def default_window(clock: Callable[[], float]) -> tuple[str, str]:
    end = datetime.fromtimestamp(clock(), UTC).replace(microsecond=0)
    return (end - timedelta(days=30)).strftime(_ISO), end.strftime(_ISO)


class _Runner:
    def __init__(self, profile, client, state, run_id, clock, sleep, rng) -> None:
        self.p, self.client, self.state = profile, client, state
        self.run_id, self.clock, self.sleep, self.rng = run_id, clock, sleep, rng
        self.by_id = {s["id"]: s for s in profile["steps"]}
        rl = profile["rate_limit"]
        self.rate = RateState(rl["limit_header"], rl["reset_header"], rl["budget_fraction"])
        self.breaker = Breaker()

    # --- templates ---------------------------------------------------------------

    def _bindings(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "window": {"start": self.state.window[0], "end": self.state.window[1]}
        }
        for s in self.p["steps"]:
            if s["bind_as"] and self.state.records.get(s["id"]):
                out[s["bind_as"]] = self.state.records[s["id"]][0]
        return out

    def _resolve(self, ref: str) -> Any:
        node: Any = self._bindings()
        for part in ref.split("."):
            if not isinstance(node, dict) or part not in node:
                raise MissingBindingError(f"no bound value for {ref!r}")
            node = node[part]
        return node

    def _render(self, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        whole = _TEMPLATE.fullmatch(value)
        if whole:
            return self._resolve(whole.group(1))
        return _TEMPLATE.sub(lambda m: str(self._resolve(m.group(1))), value)

    def _path(self, step: dict[str, Any]) -> str:
        def sub(m: re.Match) -> str:
            name = m.group(1)
            if name not in step["path_bindings"]:
                raise MissingBindingError(f"path parameter {name!r} has no binding")
            return stable_id(str(self._resolve(step["path_bindings"][name])))

        return _TEMPLATE.sub(sub, step["path"])

    # --- execution ---------------------------------------------------------------

    def _fetch(self, step: dict[str, Any], cursor: str | None) -> None:
        st = self.state
        st.step_id, st.cursor = step["id"], cursor
        if cursor is None:
            st.records[step["id"]] = []
            url = self.client.base_url + self._path(step)
            params = {k: self._render(v) for k, v in step["params"].items()}
        else:
            url, params = self.client.base_url + cursor, None
        records = st.records[step["id"]]
        binding = bool(step["bind_as"])

        def count(body: Any) -> int:
            found = find(body, step["extract"])
            return min(len(found), 1) if binding else len(found)

        pages = paginate(
            self.client,
            url,
            params,
            run_id=self.run_id,
            step_id=step["id"],
            endpoint=step["path"],
            vendor_base=self.p["base_url"],
            next_path=self.p["pagination"]["next"] if step["paginate"] else None,
            required_scopes=self.p["auth"]["required_scopes"],
            rate=self.rate,
            breaker=self.breaker,
            count_records=count,
            clock=self.clock,
            sleep=self.sleep,
            rng=self.rng,
        )
        for page in pages:
            found = find(page.body, step["extract"])
            if binding:
                if not found:
                    raise MissingBindingError(f"step {step['id']!r} returned nothing to bind")
                records[:] = [found[0]]
            else:
                records.extend(found)
            st.cursor = page.next_cursor
        if not binding:
            result = EntityResult.verified if records else EntityResult.unverified
            st.entity_results[step["id"]] = result.value
        st.cursor = None

    def execute(self, step: dict[str, Any], cursor: str | None = None) -> None:
        try:
            self._fetch(step, cursor)
        except ForbiddenError:
            on_403 = step["on_403"]
            if on_403 == "fail":
                raise
            st = self.state
            st.records.pop(step["id"], None)
            st.entity_results[step["id"]] = EntityResult.forbidden.value
            st.coverage = Coverage.partial.value
            if isinstance(on_403, dict):
                st.fallbacks[step["id"]] = on_403["fallback"]
                self.execute(self.by_id[on_403["fallback"]])


def run(
    profile: dict[str, Any],
    client: Client,
    *,
    window: tuple[str, str] | None = None,
    checkpoint: Checkpoint | None = None,
    run_id: str | None = None,
    clock: Callable[[], float] = time.time,
    sleep: Callable[[float], None] = time.sleep,
    rng: random.Random | None = None,
) -> RunResult:
    """Run every normal step in order. On failure the raised error carries ``.checkpoint``."""
    run_id = run_id or uuid.uuid4().hex
    if checkpoint is not None:
        state = Checkpoint.from_dict(checkpoint.to_dict())
    else:
        first = profile["steps"][0]["id"]
        state = Checkpoint(first, None, {}, window=list(window or default_window(clock)))
    runner = _Runner(profile, client, state, run_id, clock, sleep, rng or random.Random())
    targets = fallback_targets(profile)
    resume_id = checkpoint.step_id if checkpoint else None
    resume_owner = targets.get(resume_id, resume_id) if resume_id else None
    started = resume_owner is None
    try:
        for step in profile["steps"]:
            if step["id"] in targets:
                continue
            if not started:
                if step["id"] != resume_owner:
                    continue
                started = True
                if resume_id != step["id"]:  # stopped inside this step's fallback
                    runner.execute(runner.by_id[resume_id], checkpoint.cursor)
                    continue
                runner.execute(step, checkpoint.cursor)
                continue
            runner.execute(step)
    except CERuntimeError as e:
        e.checkpoint = Checkpoint.from_dict(state.to_dict())
        raise
    return RunResult(
        run_id=run_id,
        records=state.records,
        entity_results={k: EntityResult(v) for k, v in state.entity_results.items()},
        coverage=Coverage(state.coverage),
        fallbacks=dict(state.fallbacks),
        window=(state.window[0], state.window[1]),
    )
