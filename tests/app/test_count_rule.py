"""Count rule: mismatch when |actual - expected| > max(20% of expected, 5)."""

import pytest

from app.approvals import ExpectedCount, count_check, parse_expected


def exact(n):
    return parse_expected({"kind": "exact", "value": n})


@pytest.mark.parametrize(
    "expected,actual,result",
    [
        (10, 10, "match"),
        (10, 15, "match"),
        (10, 16, "mismatch"),
        (10, 5, "match"),
        (10, 4, "mismatch"),
        (100, 120, "match"),
        (100, 121, "mismatch"),
        (100, 80, "match"),
        (100, 79, "mismatch"),
        (3, 8, "match"),
        (3, 9, "mismatch"),
        (0, 5, "match"),
        (0, 6, "mismatch"),
    ],
)
def test_exact(expected, actual, result):
    assert count_check(actual, exact(expected)) == result


@pytest.mark.parametrize(
    "lo,hi,actual,result",
    [
        (40, 50, 45, "match"),
        (40, 50, 60, "match"),  # 10 above max; tolerance max(20% of 50, 5) = 10
        (40, 50, 61, "mismatch"),
        (40, 50, 32, "match"),  # 8 below min; tolerance max(20% of 40, 5) = 8
        (40, 50, 31, "mismatch"),
    ],
)
def test_range(lo, hi, actual, result):
    e = parse_expected({"kind": "range", "min": lo, "max": hi})
    assert count_check(actual, e) == result


def test_unsure_is_not_checked():
    assert count_check(7, parse_expected({"kind": "unsure"})) == "not_checked"
    assert count_check(None, parse_expected({"kind": "unsure"})) == "not_checked"


def test_unknown_actual_is_never_a_match():
    """A forbidden member list has no count; it cannot silently agree with the admin."""
    assert count_check(None, exact(10)) == "mismatch"


@pytest.mark.parametrize(
    "raw",
    [
        {"kind": "exact"},
        {"kind": "exact", "value": -1},
        {"kind": "range", "min": 9, "max": 3},
        {"kind": "range", "min": 1},
        {"kind": "maybe"},
        {"kind": "exact", "value": "ten"},
    ],
)
def test_invalid_expected_counts_are_rejected(raw):
    with pytest.raises(ValueError):
        parse_expected(raw)


def test_expected_count_round_trips():
    e = parse_expected({"kind": "range", "min": 4, "max": 6})
    assert isinstance(e, ExpectedCount)
    assert parse_expected(e.to_dict()) == e
