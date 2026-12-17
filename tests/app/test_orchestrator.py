"""Orchestrator: steps with plain labels, publishing rules, pauses, NEEDS_SPEC and traces."""

import json

import httpx

from harness.faults import Fault
from tests.app.conftest import TOKEN, VendorFactory, record, to_plan
from tests.runtime.conftest import Vendor, forbidden

MEMBERS = "/organization_memberships"
EXACT_3 = {"kind": "exact", "value": 3}  # members only, not invitations


def approve_and_test(orch, job):
    h = orch.plan(job)["content_hash"]
    orch.approve_plan(job, "approve", h)
    orch.run_test(job)
    return h


def test_every_step_is_stored_with_a_plain_label(orch):
    job = to_plan(orch)
    h = approve_and_test(orch, job)
    orch.approve_results(job, "approve", h, EXACT_3, None)
    rows = orch.conn.execute(
        "SELECT seq, name, status, detail_json FROM steps WHERE job_id=? ORDER BY seq", (job,)
    ).fetchall()
    names = [r["name"] for r in rows]
    assert names == [
        "ingest",
        "profiling",
        "verifying",
        "rendering",
        "testing",
        "fault_suite",
        "publishing",
    ]
    assert all(r["status"] == "done" for r in rows)
    for r in rows:
        label = json.loads(r["detail_json"])["label"]
        assert label and "GET" not in label and "endpoint" not in label.lower()
    assert [r["seq"] for r in rows] == list(range(1, len(rows) + 1))


def test_full_run_publishes_with_run_metadata(orch):
    job = to_plan(orch)
    h = approve_and_test(orch, job)
    assert orch.published(job) is None  # nothing before results approval
    orch.approve_results(job, "approve", h, EXACT_3, None)
    pub = orch.published(job)
    meta = pub["run_metadata"]
    assert meta["token_role"] == "admin"
    assert meta["coverage"] == "full"
    assert meta["entity_results"] == {
        "members": "verified",
        "invitations": "verified",
        "scheduled_events": "verified",
    }
    assert len(pub["users"]) == 5 and pub["usage"]
    assert orch.get_job(job)["state"] == "READY"


def test_results_preview_counts_mappings_and_checks(orch):
    job = to_plan(orch)
    approve_and_test(orch, job)
    res = orch.results(job)
    assert res["counts"] == {"members": 3, "invitations": 2, "scheduled_events": 3}
    assert res["run_metadata"]["coverage"] == "full"
    assert {c["name"] for c in res["checks"]} >= {"provenance", "pagination", "counts"}
    assert all(c["passed"] for c in res["checks"])
    targets = {(m["model"], m["target"]) for m in res["mappings"]}
    assert ("User", "email") in targets and ("UsageMetric", "is_proxy") in targets
    members = next(p for p in res["preview"] if p["entity"] == "members")
    row = members["rows"][0]
    assert set(row) == {"raw", "mapped", "reasons"}
    assert "…@" in row["mapped"]["email"]  # emails are masked in the preview


def test_partial_run_is_never_labelled_full(tmp_path, make_orchestrator):
    vendor = Vendor()
    vendor.on(lambda r: r.url.path == MEMBERS, forbidden())
    orch = make_orchestrator(VendorFactory(record(tmp_path / "rec", vendor)))
    job = to_plan(orch)
    h = approve_and_test(orch, job)
    res = orch.results(job)
    assert res["run_metadata"]["coverage"] == "partial"
    assert res["run_metadata"]["token_role"] == "user"  # could not read members: not an admin
    assert res["run_metadata"]["entity_results"]["members"] == "forbidden"
    assert res["counts"]["members"] is None  # unknown, never 0
    orch.approve_results(job, "approve", h, {"kind": "unsure"}, None)
    assert orch.published(job)["run_metadata"]["coverage"] == "partial"


def test_empty_entity_counts_zero_and_is_unverified(tmp_path, make_orchestrator):
    vendor = Vendor()
    empty = {"collection": [], "pagination": {"count": 0, "next_page": None}}
    vendor.on(lambda r: r.url.path.endswith("/invitations"), httpx.Response(200, json=empty))
    orch = make_orchestrator(VendorFactory(record(tmp_path / "rec", vendor)))
    job = to_plan(orch)
    approve_and_test(orch, job)
    res = orch.results(job)
    assert res["run_metadata"]["entity_results"]["invitations"] == "unverified"
    assert res["counts"]["invitations"] == 0


def test_failed_run_publishes_nothing_and_writes_a_trace(make_orchestrator, recordings):
    orch = make_orchestrator(VendorFactory(recordings, [Fault(MEMBERS, page=2, status=500)]))
    job = to_plan(orch)
    approve_and_test(orch, job)
    job_row = orch.get_job(job)
    assert job_row["state"] == "FAILED"
    assert orch.published(job) is None
    trace = orch.trace(job)
    assert trace["job_id"] == job and trace["state"] == "FAILED"
    assert trace["reason"] == "test_failed"
    assert trace["failure"]["error"] == "UpstreamError"
    assert trace["config"]["base_url"] == "https://api.calendly.com"
    assert any(r["path"] == MEMBERS and r["status"] == 500 for r in trace["requests"])
    assert [s["name"] for s in trace["steps"]][-1] == "testing"
    assert (orch.deps.data_dir / "traces" / f"{job}.json").exists()


def test_401_pauses_and_a_new_token_resumes(make_orchestrator, recordings):
    factory = VendorFactory(recordings, [Fault("/users/me", page=1, status=401, times=1)])
    orch = make_orchestrator(factory)
    job = to_plan(orch)
    approve_and_test(orch, job)
    job_row = orch.get_job(job)
    assert job_row["state"] == "PAUSED_AUTH"
    assert job_row["token_status"] == "rejected"
    assert job_row["next_step"]
    orch.submit_token(job, TOKEN + "-new")
    assert orch.get_job(job)["state"] == "AWAITING_RESULTS_APPROVAL"
    assert factory.calls[-1][1] == TOKEN + "-new"


def test_missing_token_pauses_after_approval(orch, vendor_factory):
    job = to_plan(orch, token=None)
    approve_and_test(orch, job)
    job_row = orch.get_job(job)
    assert job_row["state"] == "PAUSED_AUTH" and job_row["token_status"] == "missing"
    assert vendor_factory.calls == []
    orch.submit_token(job, TOKEN)
    assert orch.get_job(job)["state"] == "AWAITING_RESULTS_APPROVAL"


def test_forbidden_required_step_pauses_for_permission(make_orchestrator, recordings):
    factory = VendorFactory(recordings, [Fault("/users/me", page=1, status=403)])
    orch = make_orchestrator(factory)
    job = to_plan(orch)
    approve_and_test(orch, job)
    job_row = orch.get_job(job)
    assert job_row["state"] == "PAUSED_PERMISSION"
    assert "current_user" in job_row["message"]


def test_failed_checks_hold_for_review(make_orchestrator, recordings, monkeypatch):
    import harness.assertions as a

    monkeypatch.setattr(a, "check_provenance", lambda *_: a.Check("provenance", False, "forged"))
    orch = make_orchestrator(VendorFactory(recordings))
    job = to_plan(orch)
    approve_and_test(orch, job)
    assert orch.get_job(job)["state"] == "HELD_FOR_REVIEW"
    assert orch.published(job) is None


def test_unknown_app_needs_spec_and_writes_a_trace(orch, vendor_factory):
    job = orch.create_job("Nonexistent App", None)
    orch.build(job)
    assert orch.get_job(job)["state"] == "NEEDS_SPEC"
    trace = orch.trace(job)
    assert trace["state"] == "NEEDS_SPEC" and trace["reason"] == "no_spec_found"
    assert trace["config"] is None
    assert vendor_factory.calls == []


def test_ready_job_has_no_trace(orch):
    import pytest

    from app.orchestrator import NoTrace

    job = to_plan(orch)
    h = approve_and_test(orch, job)
    orch.approve_results(job, "approve", h, EXACT_3, None)
    with pytest.raises(NoTrace):
        orch.trace(job)


def test_results_approval_requires_the_results_state(orch):
    import pytest

    from app.orchestrator import NotReady

    job = to_plan(orch)
    h = orch.plan(job)["content_hash"]
    with pytest.raises(NotReady):
        orch.results(job)
    with pytest.raises(NotReady):
        orch.approve_results(job, "approve", h, EXACT_3, None)
