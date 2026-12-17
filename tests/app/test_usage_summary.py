"""Job and results responses carry step labels and a usage summary; unknown stays unknown."""

from tests.app.conftest import VendorFactory, record, to_plan
from tests.runtime.conftest import Vendor, forbidden, is_org_events, is_self_events


def approve_and_test(orch, job):
    h = orch.plan(job)["content_hash"]
    orch.approve_plan(job, "approve", h)
    orch.run_test(job)


def test_job_and_results_carry_the_usage_summary(orch):
    job = to_plan(orch)
    assert orch.get_job(job)["usage"] is None  # nothing read yet
    approve_and_test(orch, job)
    usage = orch.results(job)["usage"]
    assert usage == orch.get_job(job)["usage"]
    assert usage["metrics"] > 0 and usage["people"] > 0 and usage["total"] > 0
    assert usage["is_proxy"] is True
    labels = [s["label"] for s in orch.get_job(job)["steps"]]
    assert labels and all(labels) and "Running a small test against Calendly" in labels


def test_unreadable_usage_is_unknown_not_zero(tmp_path, make_orchestrator):
    vendor = Vendor()
    vendor.on(is_org_events, forbidden())
    vendor.on(is_self_events, forbidden())
    orch = make_orchestrator(VendorFactory(record(tmp_path / "rec", vendor)))
    job = to_plan(orch)
    approve_and_test(orch, job)
    usage = orch.results(job)["usage"]
    assert usage["metrics"] is None and usage["total"] is None and usage["is_proxy"] is None
