"""What happens to an imperfect answer: tidied if a stray source is all that is wrong, asked for
once more if it is invalid, and only then replaced by the hand-checked plan."""

import copy
import json
import logging

import pytest

from app.orchestrator import BACKUP_PROFILES
from builder import extract as ex
from builder.profile import SCHEMA_PATH
from model import adapter
from model.adapter import ProviderError, SchemaInvalidOutput

from .conftest import calendly_profile

SCHEMA = json.loads(SCHEMA_PATH.read_text())


class Model:
    """Gives each answer in turn, then keeps giving the last one."""

    name = model = "stub"

    def __init__(self, *answers) -> None:
        self.answers, self.calls = answers, 0

    def complete(self, prompt, json_schema):
        answer = self.answers[min(self.calls, len(self.answers) - 1)]
        self.calls += 1
        if isinstance(answer, Exception):
            raise answer
        return copy.deepcopy(answer), 1, 1


@pytest.fixture
def use(monkeypatch):
    def _use(*answers) -> Model:
        model = Model(*answers)
        monkeypatch.setattr(adapter, "get_provider", lambda: model)
        monkeypatch.setattr(adapter, "get_fallback_provider", lambda: None)
        return model

    return _use


@pytest.fixture
def build(make_orchestrator, vendor_factory):
    orch = make_orchestrator(vendor_factory, backup_profiles=BACKUP_PROFILES, model_retries=1)

    def _build() -> dict:
        job = orch.create_job("Calendly", None)
        orch.build(job)
        assert orch.get_job(job)["state"] == "AWAITING_PLAN_APPROVAL"
        return {**orch.detail(job), "notice": orch.plan(job)["notice"]}

    return _build


def rows(profile, model, wanted):
    return [r for r in profile["mappings"][model] if wanted(r["transform"])]


def is_const(transform) -> bool:
    return isinstance(transform, dict) and "const" in transform


def is_count(transform) -> bool:
    return transform == "count"


def stray(const_source) -> dict:
    """Calls 4 and 5 of the 25 December probe: right in every way but a source with no meaning."""
    plan = calendly_profile()
    rows(plan, "User", is_const)[-1]["source"] = const_source
    rows(plan, "UsageMetric", is_count)[0]["source"] = None
    return plan


def invalid() -> dict:
    return {**calendly_profile(), "confidence": 0.9}


@pytest.mark.parametrize("source", ["$.status", None])
def test_a_source_with_no_meaning_is_removed_and_the_plan_accepted(use, build, caplog, source):
    model = use(stray(source))
    with caplog.at_level(logging.WARNING):
        out = build()
    assert model.calls == 1
    assert out["source"] is None and out["notice"] is None  # the model's own plan
    assert out["config"] == calendly_profile()  # fixed values and all else unchanged
    assert '{"event":"mapping_rows_cleaned","rows":2}' in caplog.text


def test_a_fixed_value_row_keeps_its_value():
    plan = stray("$.status")
    before = [r["transform"] for r in rows(plan, "User", is_const)]
    ex._clean_rows(plan)
    after = rows(plan, "User", is_const)
    assert [r["transform"] for r in after] == before and before
    assert all("source" not in r and r["reason"] for r in after)


def test_nothing_else_is_cleaned():
    plan = calendly_profile()
    rows(plan, "UsageMetric", is_count)[0]["source"] = "$.event_memberships[*]"
    plan["mappings"]["User"][0]["source"] = None  # a real field with no source stays broken
    before = copy.deepcopy(plan)
    ex._clean_rows(plan)
    assert plan == before
    for odd in (None, [], "x", {}, {"mappings": None}, {"mappings": {"User": [None, 3]}}):
        ex._clean_rows(odd)


def test_an_answer_that_breaks_the_schema_is_still_rejected(use):
    use({**stray("$.status"), "confidence": 0.9})
    with pytest.raises(SchemaInvalidOutput, match="confidence"):
        ex.complete_structured("p", SCHEMA)
    broken = stray("$.status")
    broken["mappings"]["User"][0]["source"] = None
    use(broken)
    with pytest.raises(SchemaInvalidOutput):
        ex.complete_structured("p", SCHEMA)


def ghost() -> dict:
    plan = calendly_profile()
    plan["mappings"]["User"][0]["step"] = "ghost"  # fits the schema, but names no step
    return plan


@pytest.mark.parametrize("bad", [invalid, ghost])
def test_an_invalid_plan_gets_one_more_try_then_the_backup(use, build, bad):
    model = use(bad())
    out = build()
    assert model.calls == 2
    assert out["source"] == "engineer-corrected" and "checked by hand" in out["notice"]


def test_the_second_answer_is_used_when_it_is_good(use, build):
    model = use(invalid(), calendly_profile())
    out = build()
    assert model.calls == 2
    assert out["source"] is None and out["config"] == calendly_profile()


@pytest.mark.parametrize("busy_first", [True, False])
def test_a_busy_service_and_an_invalid_plan_share_the_one_retry(use, build, busy_first):
    answers = [ProviderError("HTTP 503"), invalid()]
    model = use(*(answers if busy_first else reversed(answers)), calendly_profile())
    assert build()["source"] == "engineer-corrected"
    assert model.calls == 2
