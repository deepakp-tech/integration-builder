"""Build-job state machine: the happy path, side exits, and illegal transitions raising."""

import pytest

from app.states import TERMINAL, IllegalTransition, JobState, check_transition

S = JobState
HAPPY = [
    S.NEW,
    S.INGESTING,
    S.PROFILING,
    S.VERIFYING,
    S.AWAITING_PLAN_APPROVAL,
    S.TESTING,
    S.AWAITING_RESULTS_APPROVAL,
    S.READY,
]


def test_happy_path_is_legal():
    for a, b in zip(HAPPY, HAPPY[1:], strict=False):
        check_transition(a, b)


@pytest.mark.parametrize(
    "a,b",
    [
        (S.INGESTING, S.NEEDS_SPEC),
        (S.INGESTING, S.FAILED),
        (S.PROFILING, S.FAILED),
        (S.VERIFYING, S.FAILED),
        (S.AWAITING_PLAN_APPROVAL, S.FAILED),
        (S.TESTING, S.PAUSED_AUTH),
        (S.TESTING, S.PAUSED_PERMISSION),
        (S.TESTING, S.HELD_FOR_REVIEW),
        (S.TESTING, S.FAILED),
        (S.PAUSED_AUTH, S.TESTING),
        (S.PAUSED_PERMISSION, S.TESTING),
        (S.AWAITING_RESULTS_APPROVAL, S.FAILED),
    ],
)
def test_side_exits_are_legal(a, b):
    check_transition(a, b)


@pytest.mark.parametrize(
    "a,b",
    [
        (S.NEW, S.TESTING),
        (S.INGESTING, S.AWAITING_PLAN_APPROVAL),
        (S.PROFILING, S.TESTING),
        (S.AWAITING_PLAN_APPROVAL, S.READY),
        (S.AWAITING_PLAN_APPROVAL, S.AWAITING_RESULTS_APPROVAL),
        (S.TESTING, S.READY),
        (S.HELD_FOR_REVIEW, S.READY),
        (S.PAUSED_AUTH, S.READY),
        (S.READY, S.TESTING),
        (S.FAILED, S.TESTING),
        (S.NEEDS_SPEC, S.PROFILING),
        (S.TESTING, S.TESTING),
    ],
)
def test_illegal_transitions_raise(a, b):
    with pytest.raises(IllegalTransition):
        check_transition(a, b)


def test_terminal_states_have_no_exit():
    assert {S.READY, S.FAILED, S.NEEDS_SPEC} == TERMINAL
    for t in TERMINAL:
        for b in S:
            with pytest.raises(IllegalTransition):
                check_transition(t, b)
