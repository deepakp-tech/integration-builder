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
