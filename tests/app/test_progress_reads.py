"""GET /jobs/{id} shows what has been read so far, and the fault suite once it has run."""

import httpx

from ce_runtime.client import Client
from harness.faults import Fault
from tests.app.conftest import MEMBERS, VendorFactory, to_plan


class _Watch(httpx.BaseTransport):
    """Snapshots the job's counters before each vendor request."""

    def __init__(self, inner, look) -> None:
        self.inner, self.look, self.tag = inner, look, None

    def handle_request(self, request):
        self.look(request)
        self.inner.tag = self.tag
        return self.inner.handle_request(request)


def approve_and_test(orch, job):
    orch.approve_plan(job, "approve", orch.plan(job)["content_hash"])
    orch.run_test(job)


def by_entity(job_body):
    return {r["entity"]: r for r in job_body["reads"]}


def test_nothing_read_yet_is_empty_and_faults_are_unknown(orch):
    body = orch.get_job(to_plan(orch))
    assert body["reads"] == [] and body["faults"] is None


def test_counters_grow_while_the_test_runs(orch, vendor_factory):
    seen = []
    job = to_plan(orch)

    def factory(base_url, token, job_dir):
        client = vendor_factory(base_url, token, job_dir)
        look = lambda _: seen.append(by_entity(orch.get_job(job)))  # noqa: E731
        return Client(base_url, transport=_Watch(client.egress, look))

    orch.deps.vendor_client = factory
    approve_and_test(orch, job)
    members = [s["members"]["pages"] for s in seen if "members" in s]
    assert members == sorted(members) and len(set(members)) > 1  # visible mid-run, growing
    final = by_entity(orch.get_job(job))
    assert final["members"]["records"] == 3 and final["members"]["pages"] >= 2
    assert final["members"]["label"] == "Members"
    assert final["invitations"]["records"] == 2
    assert "current_user" not in final


def test_a_refused_entity_has_unknown_records_not_zero(make_orchestrator, recordings):
    factory = VendorFactory(recordings, [Fault(MEMBERS, page=1, status=403, times=None)])
    orch = make_orchestrator(factory)
    job = to_plan(orch)
    approve_and_test(orch, job)
    members = by_entity(orch.get_job(job)).get("members")
    assert members is None or (members["pages"] == 0 and members["records"] is None)


def test_faults_are_on_the_job_once_the_suite_has_run(orch):
    job = to_plan(orch)
    approve_and_test(orch, job)
    assert orch.get_job(job)["faults"] == orch.results(job)["faults"]


def test_a_held_job_shows_which_test_failed(orch, monkeypatch):
    import app.orchestrator as orch_mod

    real = orch_mod.run_fault_suite

    def patched(*a, **kw):
        out = real(*a, **kw)
        out[-1]["result"] = "failed"
        return out

    monkeypatch.setattr(orch_mod, "run_fault_suite", patched)
    job = to_plan(orch)
    approve_and_test(orch, job)
    body = orch.get_job(job)
    assert body["state"] == "HELD_FOR_REVIEW"
    assert [f["name"] for f in body["faults"] if f["result"] == "failed"] == ["repeated_cursor"]
