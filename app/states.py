"""Build-job state machine. Illegal transitions raise ``IllegalTransition``."""

from enum import StrEnum


class JobState(StrEnum):
    NEW = "NEW"
    INGESTING = "INGESTING"
    NEEDS_SPEC = "NEEDS_SPEC"
    PROFILING = "PROFILING"
    VERIFYING = "VERIFYING"
    AWAITING_PLAN_APPROVAL = "AWAITING_PLAN_APPROVAL"
    TESTING = "TESTING"
    AWAITING_RESULTS_APPROVAL = "AWAITING_RESULTS_APPROVAL"
    READY = "READY"
    FAILED = "FAILED"
    PAUSED_AUTH = "PAUSED_AUTH"
    PAUSED_PERMISSION = "PAUSED_PERMISSION"
    HELD_FOR_REVIEW = "HELD_FOR_REVIEW"
    NEEDS_REVIEW = "NEEDS_REVIEW"  # the plan failed verification, also after one repair


S = JobState
TRANSITIONS: dict[JobState, frozenset[JobState]] = {
    S.NEW: frozenset({S.INGESTING}),
    S.INGESTING: frozenset({S.PROFILING, S.NEEDS_SPEC, S.FAILED}),
    S.PROFILING: frozenset({S.VERIFYING, S.FAILED}),
    S.VERIFYING: frozenset({S.AWAITING_PLAN_APPROVAL, S.NEEDS_REVIEW, S.FAILED}),
    S.AWAITING_PLAN_APPROVAL: frozenset({S.TESTING, S.FAILED}),
    S.TESTING: frozenset(
        {
            S.AWAITING_RESULTS_APPROVAL,
            S.PAUSED_AUTH,
            S.PAUSED_PERMISSION,
            S.HELD_FOR_REVIEW,
            S.FAILED,
        }
    ),
    S.PAUSED_AUTH: frozenset({S.TESTING, S.FAILED}),
    S.PAUSED_PERMISSION: frozenset({S.TESTING, S.FAILED}),
    S.HELD_FOR_REVIEW: frozenset({S.FAILED}),
    S.NEEDS_REVIEW: frozenset({S.FAILED}),
    S.AWAITING_RESULTS_APPROVAL: frozenset({S.READY, S.FAILED}),
    S.READY: frozenset(),
    S.FAILED: frozenset(),
    S.NEEDS_SPEC: frozenset(),
}
TERMINAL = frozenset(s for s, nxt in TRANSITIONS.items() if not nxt)


class IllegalTransition(Exception):
    def __init__(self, current: JobState, target: JobState) -> None:
        super().__init__(f"cannot move a job from {current} to {target}")
        self.current, self.target = current, target


def check_transition(current: JobState | str, target: JobState | str) -> None:
    a, b = JobState(current), JobState(target)
    if b not in TRANSITIONS[a]:
        raise IllegalTransition(a, b)
