"""Approvals bind to the config + code hash; no vendor request happens before plan approval."""

import json

import pytest

from app.orchestrator import CountMismatch, HashMismatch, NotReady
from app.states import IllegalTransition
from tests.app.conftest import to_plan

EXACT_3 = {"kind": "exact", "value": 3}  # the synthetic organization has 3 members


def test_before_plan_approval_every_vendor_request_is_a_connection_test(orch, vendor_factory):
    job = to_plan(orch)
    assert orch.get_job(job)["state"] == "AWAITING_PLAN_APPROVAL"
    assert vendor_factory.calls == []  # building the plan alone builds no vendor client
    assert vendor_factory.exchanges() == []
    orch.connection_test(job)  # the only vendor traffic allowed before Approval 1
    before = vendor_factory.exchanges()
    assert before
    assert all(e.tag == "connection_test" for e in before)
    h = orch.plan(job)["content_hash"]
    orch.approve_plan(job, "approve", h)
    assert len(vendor_factory.exchanges()) == len(before)  # approval alone sends nothing
    orch.run_test(job)
    after = vendor_factory.exchanges()[len(before) :]
    assert after and after[0].path == "/users/me"
    assert all(e.tag != "connection_test" for e in after)


def test_plan_approval_stores_the_content_hash(orch):
    job = to_plan(orch)
    h = orch.plan(job)["content_hash"]
    assert h.startswith("sha256:") and len(h) == len("sha256:") + 64
    out = orch.approve_plan(job, "approve", h)
    assert out["kind"] == "plan" and out["content_hash"] == h and out["job_state"] == "TESTING"
    row = orch.conn.execute("SELECT kind, content_hash FROM approvals WHERE job_id=?", (job,))
    assert [tuple(r) for r in row] == [("plan", h)]


def test_plan_approval_with_a_stale_hash_is_refused(orch):
    job = to_plan(orch)
    with pytest.raises(HashMismatch):
        orch.approve_plan(job, "approve", "sha256:" + "0" * 64)
    assert orch.get_job(job)["state"] == "AWAITING_PLAN_APPROVAL"


def test_plan_cannot_be_approved_before_it_is_ready(orch):
    job = orch.create_job("Calendly", None)
    with pytest.raises(NotReady):
        orch.plan(job)
    with pytest.raises((NotReady, IllegalTransition)):
        orch.approve_plan(job, "approve", "sha256:" + "0" * 64)


def test_a_config_change_invalidates_both_approvals(orch):
    job = to_plan(orch)
    h = orch.plan(job)["content_hash"]
    orch.approve_plan(job, "approve", h)
    orch.run_test(job)
    assert orch.get_job(job)["state"] == "AWAITING_RESULTS_APPROVAL"
    assert orch.valid_approvals(job) == {"plan"}

    config = json.loads(
        orch.conn.execute("SELECT config_json FROM jobs WHERE id=?", (job,)).fetchone()[0]
    )
    config["steps"][1]["params"]["status"] = "active"  # anything at all
    orch.conn.execute("UPDATE jobs SET config_json=? WHERE id=?", (json.dumps(config), job))
    orch.conn.commit()

    assert orch.current_hash(job) != h
    assert orch.valid_approvals(job) == set()  # the plan approval no longer counts
    with pytest.raises(HashMismatch):
        orch.approve_results(job, "approve", h, EXACT_3, None)
    with pytest.raises(HashMismatch):
        orch.approve_results(job, "approve", orch.current_hash(job), EXACT_3, None)
    assert orch.get_job(job)["state"] == "AWAITING_RESULTS_APPROVAL"


def test_results_approval_publishes_with_the_same_hash(orch):
    job = to_plan(orch)
    h = orch.plan(job)["content_hash"]
    orch.approve_plan(job, "approve", h)
    orch.run_test(job)
    out = orch.approve_results(job, "approve", h, EXACT_3, None)
    assert out == {
        "approval_id": out["approval_id"],
        "kind": "results",
        "content_hash": h,
        "count_check": "match",
        "job_state": "READY",
    }
    assert orch.valid_approvals(job) == {"plan", "results"}


def test_count_mismatch_needs_stored_acknowledgment(orch):
    job = to_plan(orch)
    h = orch.plan(job)["content_hash"]
    orch.approve_plan(job, "approve", h)
    orch.run_test(job)
    far = {"kind": "exact", "value": 40}  # 3 members found; tolerance 8
    with pytest.raises(CountMismatch):
        orch.approve_results(job, "approve", h, far, None)
    with pytest.raises(CountMismatch):
        orch.approve_results(job, "approve", h, far, "   ")
    assert orch.get_job(job)["state"] == "AWAITING_RESULTS_APPROVAL"
    ack = "We removed 35 contractors last week."
    out = orch.approve_results(job, "approve", h, far, ack)
    assert out["count_check"] == "mismatch_acknowledged"
    row = orch.conn.execute(
        "SELECT expected_count, acknowledgment FROM approvals WHERE kind='results' AND job_id=?",
        (job,),
    ).fetchone()
    assert json.loads(row["expected_count"]) == far and row["acknowledgment"] == ack


def test_unsure_skips_the_count_check_and_is_recorded(orch):
    job = to_plan(orch)
    h = orch.plan(job)["content_hash"]
    orch.approve_plan(job, "approve", h)
    orch.run_test(job)
    out = orch.approve_results(job, "approve", h, {"kind": "unsure"}, None)
    assert out["count_check"] == "not_checked"
    row = orch.conn.execute(
        "SELECT expected_count FROM approvals WHERE kind='results' AND job_id=?", (job,)
    ).fetchone()
    assert json.loads(row["expected_count"]) == {"kind": "unsure"}


def test_rejecting_the_plan_fails_the_job_without_vendor_traffic(orch, vendor_factory):
    job = to_plan(orch)
    h = orch.plan(job)["content_hash"]
    orch.approve_plan(job, "reject", h, reason="Wrong app")
    assert orch.get_job(job)["state"] == "FAILED"
    assert vendor_factory.calls == []
