"""Reads answer at once while a job is working."""

import threading

import httpx

from tests.app.conftest import TOKEN, docs_handler, to_plan


def quickly(fn):
    out = []
    t = threading.Thread(target=lambda: out.append(fn()), daemon=True)
    t.start()
    t.join(2)
    assert not t.is_alive(), "blocked behind the running job"
    return out[0]


def test_reads_and_token_do_not_wait_for_the_build(orch):
    entered, release = threading.Event(), threading.Event()

    def slow(r: httpx.Request) -> httpx.Response:
        entered.set()
        release.wait(10)
        return docs_handler(r)

    orch.deps.docs_client = httpx.Client(transport=httpx.MockTransport(slow))
    job = orch.create_job("Calendly", None)
    builder = threading.Thread(target=orch.build, args=(job,), daemon=True)
    builder.start()
    assert entered.wait(5)
    try:
        row = quickly(lambda: orch.get_job(job))
        assert row["state"] == "INGESTING"
        assert row["steps"][0]["label"] == "Finding Calendly's API description"
        assert row["steps"][0]["status"] == "started"
        assert quickly(orch.list_jobs)[0]["id"] == job
        assert quickly(lambda: orch.detail(job))["job"]["id"] == job
        assert quickly(lambda: orch.submit_token(job, TOKEN)) == "connected"
        assert quickly(lambda: orch.connection_test(job))["token_role"] == "admin"
    finally:
        release.set()
        builder.join(10)
    assert orch.get_job(job)["state"] == "AWAITING_PLAN_APPROVAL"


def test_a_resume_can_be_handed_to_the_background(make_orchestrator, recordings):
    from harness.faults import Fault
    from tests.app.conftest import VendorFactory

    factory = VendorFactory(recordings, [Fault("/users/me", page=1, status=401, times=1)])
    orch = make_orchestrator(factory)
    job = to_plan(orch)
    h = orch.plan(job)["content_hash"]
    orch.approve_plan(job, "approve", h)
    orch.run_test(job)
    assert orch.get_job(job)["state"] == "PAUSED_AUTH"
    later = []
    orch.submit_token(job, TOKEN, spawn=lambda fn, *a: later.append((fn, a)))
    assert orch.get_job(job)["state"] == "TESTING"
    fn, args = later[0]
    fn(*args)
    assert orch.get_job(job)["state"] == "AWAITING_RESULTS_APPROVAL"
