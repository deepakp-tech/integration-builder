"""A READY connector for the same app and spec is reused: no model call."""

import httpx

from builder import extract as ex
from tests.app.conftest import SPEC, TOKEN, to_plan


def ready_job(orch):
    job = to_plan(orch)
    h = orch.plan(job)["content_hash"]
    orch.approve_plan(job, "approve", h)
    orch.run_test(job)
    orch.approve_results(job, "approve", h, {"kind": "exact", "value": 3}, None)
    assert orch.get_job(job)["state"] == "READY"
    return job, h


def forbid_model(monkeypatch):
    def refuse(*_a):
        raise AssertionError("the model was called")

    monkeypatch.setattr(ex, "complete_structured", refuse)


def test_a_reused_job_makes_no_model_call_and_runs_its_own_checks(
    orch, monkeypatch, vendor_factory
):
    first, h = ready_job(orch)
    forbid_model(monkeypatch)
    job = to_plan(orch, token="tok-SECOND-1234567")
    assert orch.get_job(job)["state"] == "AWAITING_PLAN_APPROVAL"
    plan = orch.plan(job)
    assert plan["content_hash"] == h
    assert plan["notice"] == "Using the approved Calendly connector"
    assert orch.detail(job)["code"] == orch.detail(first)["code"]
    assert orch.detail(job)["model_usage"]["input_tokens"] == 0
    assert orch.valid_approvals(job) == set()  # its own approvals are still needed
    assert orch.connection_test(job)["token_role"] == "admin"
    orch.approve_plan(job, "approve", h)
    orch.run_test(job)
    assert vendor_factory.calls[-1][1] == "tok-SECOND-1234567"
    out = orch.approve_results(job, "approve", h, {"kind": "exact", "value": 3}, None)
    assert out["job_state"] == "READY"


def test_no_reuse_without_a_ready_connector(orch):
    to_plan(orch)
    job = to_plan(orch)
    assert orch.plan(job)["notice"] is None
    assert orch.detail(job)["model_usage"]["input_tokens"] > 0


def test_no_reuse_when_the_spec_changed(orch):
    ready_job(orch)

    def changed(r: httpx.Request) -> httpx.Response:
        if r.url.path == "/openapi.json":
            return httpx.Response(200, content=SPEC + b"\n")  # different hash, same shapes
        return httpx.Response(404)

    orch.deps.docs_client = httpx.Client(transport=httpx.MockTransport(changed))
    job = to_plan(orch, token=TOKEN)
    assert orch.plan(job)["notice"] is None
