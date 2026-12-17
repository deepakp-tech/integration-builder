"""POST /jobs/{id}/safety-demo: a POST to the confirmed host is stopped by the egress guard and
never sent; the answer is the blocked log entry."""

import httpx
from fastapi.testclient import TestClient

import ce_runtime.egress as egress_mod
from app.api import create_app
from tests.app.conftest import TOKEN, to_plan


def forbid_sending(monkeypatch) -> list:
    """Any way out of the guard, or out of the process, records the attempt and fails."""
    sent: list = []

    def out(self, request, *a, **kw):
        sent.append(request)
        raise AssertionError(f"a request left the guard: {request.method} {request.url}")

    monkeypatch.setattr(egress_mod.EgressTransport, "_send", out)
    monkeypatch.setattr(egress_mod.EgressTransport, "_replay", out)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", out)
    return sent


def test_the_attempt_is_blocked_and_never_sent(orch, vendor_factory, monkeypatch, caplog):
    job = to_plan(orch)
    sent = forbid_sending(monkeypatch)
    r = TestClient(create_app(orch)).post(f"/api/jobs/{job}/safety-demo", json={})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["allowed"] is False and body["sent"] is False
    assert body["reason"] == "Blocked: only read requests may reach Calendly."
    assert body["technical"] == {
        "method": "POST",
        "host": "api.calendly.com",
        "path": "/organization_memberships",
        "rule": "method_not_allowed",
    }
    assert body["at"]
    assert sent == [] and vendor_factory.calls == []
    assert "egress_blocked" in caplog.text
    assert TOKEN not in r.text and TOKEN not in caplog.text


def test_it_changes_nothing_about_the_job(orch):
    job = to_plan(orch)
    before = orch.get_job(job)
    orch.safety_demo(job)
    assert orch.get_job(job) == before


def test_without_a_confirmed_host_there_is_nothing_to_try(orch, vendor_factory):
    api = TestClient(create_app(orch))
    job = orch.create_job("Calendly", None)
    r = api.post(f"/api/jobs/{job}/safety-demo", json={})
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_ready"
    assert api.post("/api/jobs/job_nope/safety-demo", json={}).status_code == 404
