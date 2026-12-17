"""Per-job fault suite: after the test run, the job's recordings are replayed through five fault
cases; results land in ``faults`` with plain labels. No vendor calls."""

import re

import ce_runtime.egress as egress_mod
from harness.faults import Fault
from tests.app.conftest import MEMBERS, VendorFactory, to_plan

NAMES = ["server_error_mid_page", "forbidden", "token_rejected", "rate_limited", "repeated_cursor"]


def approve_and_test(orch, job):
    h = orch.plan(job)["content_hash"]
    orch.approve_plan(job, "approve", h)
    orch.run_test(job)
    return h


def test_results_carry_five_fault_cases_with_plain_labels(orch):
    job = to_plan(orch)
    approve_and_test(orch, job)
    faults = orch.results(job)["faults"]
    assert [f["name"] for f in faults] == NAMES
    for f in faults:
        assert f["result"] == "passed", f
        assert f["label"] and f["expected"] and f["message"]
        plain = " ".join((f["label"], f["expected"], f["message"]))
        assert not re.search(r"\b[1-5]\d\d\b", plain), plain  # no status codes outside technical
        assert "GET" not in plain and "/" not in plain
        assert f["technical"]["path"].startswith("/")


def test_fault_suite_makes_no_vendor_calls(orch, vendor_factory, monkeypatch):
    built = []
    real_init = egress_mod.EgressTransport.__init__

    def spy(self, *a, **kw):
        built.append((kw.get("mode", "live"), kw.get("token")))
        real_init(self, *a, **kw)

    job = to_plan(orch)
    h = orch.plan(job)["content_hash"]
    orch.approve_plan(job, "approve", h)
    monkeypatch.setattr(egress_mod.EgressTransport, "__init__", spy)
    orch.run_test(job)
    assert len(vendor_factory.calls) == 1  # one vendor client: the test run itself
    assert len(built) == 1 + len(NAMES)  # the test run, then one replay per fault case
    assert all(mode == "replay" and token is None for mode, token in built[1:])
    requests = orch.detail(job)["requests"]
    assert len(requests) == len(vendor_factory.exchanges())  # fault replays are not requests


def test_fault_suite_is_a_step_with_a_plain_label(orch):
    job = to_plan(orch)
    approve_and_test(orch, job)
    names = [s["name"] for s in orch.detail(job)["steps"]]
    assert names[-2:] == ["testing", "fault_suite"]


def test_no_fault_suite_when_the_test_run_fails(make_orchestrator, recordings):
    orch = make_orchestrator(VendorFactory(recordings, [Fault(MEMBERS, page=2, status=500)]))
    job = to_plan(orch)
    approve_and_test(orch, job)
    assert orch.get_job(job)["state"] == "FAILED"
    names = [s["name"] for s in orch.detail(job)["steps"]]
    assert "fault_suite" not in names


def _with_result(monkeypatch, name: str, result: str) -> None:
    import app.orchestrator as orch_mod

    real = orch_mod.run_fault_suite

    def patched(*a, **kw):
        out = real(*a, **kw)
        for f in out:
            if f["name"] == name:
                f["result"], f["message"] = result, "Forced for this test."
        return out

    monkeypatch.setattr(orch_mod, "run_fault_suite", patched)


def test_a_failed_fault_case_holds_the_job_for_review(orch, monkeypatch):
    _with_result(monkeypatch, "repeated_cursor", "failed")
    job = to_plan(orch)
    approve_and_test(orch, job)
    row = orch.get_job(job)
    assert row["state"] == "HELD_FOR_REVIEW"
    assert row["message"] == (
        "One of our safety tests failed, so an engineer will check this before it goes live."
    )
    assert orch.published(job) is None
    failure = orch.conn.execute("SELECT failure_json FROM jobs WHERE id=?", (job,)).fetchone()[0]
    assert "repeated_cursor" in failure


def test_a_not_tried_fault_case_does_not_hold_the_job(orch, monkeypatch):
    _with_result(monkeypatch, "rate_limited", "not_tried")
    job = to_plan(orch)
    approve_and_test(orch, job)
    assert orch.get_job(job)["state"] == "AWAITING_RESULTS_APPROVAL"
    faults = {f["name"]: f["result"] for f in orch.results(job)["faults"]}
    assert faults["rate_limited"] == "not_tried"  # still shown in the results
