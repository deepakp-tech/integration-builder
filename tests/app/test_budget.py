"""Budgets: steps and $1.50 of model cost; exceeding either fails the job with the reason."""

from tests.app.conftest import to_plan


def test_cost_over_budget_fails_with_the_reason(orch, monkeypatch, vendor_factory):
    monkeypatch.setenv("MODEL_PRICE_IN_PER_MTOK", "1000000")  # any real prompt costs > $1.50
    job = to_plan(orch)
    j = orch.get_job(job)
    assert j["state"] == "FAILED"
    assert "1.50" in j["message"]
    trace = orch.trace(job)
    assert trace["reason"] == "budget_exceeded"
    assert trace["failure"]["budget"] == "cost"
    assert trace["model_usage"]["cost_usd"] > 1.5
    assert vendor_factory.calls == []


def test_cost_within_budget_passes(orch):
    job = to_plan(orch)
    assert orch.get_job(job)["state"] == "AWAITING_PLAN_APPROVAL"
    assert orch.detail(job)["model_usage"]["cost_usd"] <= 1.5


def test_step_budget_fails_with_the_reason(make_orchestrator, vendor_factory):
    orch = make_orchestrator(vendor_factory, max_steps=2)
    job = to_plan(orch)
    assert orch.get_job(job)["state"] == "FAILED"
    trace = orch.trace(job)
    assert trace["reason"] == "budget_exceeded"
    assert trace["failure"]["budget"] == "steps"
    assert len(trace["steps"]) == 2
