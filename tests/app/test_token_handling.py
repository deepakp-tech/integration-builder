"""The token is held in memory for one job, given to the egress guard, never written or returned."""

import logging

from fastapi.testclient import TestClient

from app.api import create_app
from harness.faults import Fault
from tests.app.conftest import TOKEN, VendorFactory


def every_file_under(path):
    return [p for p in path.rglob("*") if p.is_file()]


def run_api_job(api, app_name="Calendly", expected=None):
    bodies = []

    def call(method, url, **kw):
        r = api.request(method, url, **kw)
        bodies.append(r.text + str(dict(r.headers)))
        return r

    job = call("POST", "/api/jobs", json={"app_name": app_name, "docs_url": None}).json()["id"]
    call("POST", f"/api/jobs/{job}/token", json={"token": TOKEN})
    call("GET", f"/api/jobs/{job}")
    plan = call("GET", f"/api/jobs/{job}/plan")
    if plan.status_code == 200:
        h = plan.json()["content_hash"]
        call(
            "POST",
            f"/api/jobs/{job}/approvals/plan",
            json={"decision": "approve", "content_hash": h},
        )
        call("GET", f"/api/jobs/{job}/results")
        call(
            "POST",
            f"/api/jobs/{job}/approvals/results",
            json={
                "decision": "approve",
                "content_hash": h,
                "expected_count": expected or {"kind": "unsure"},
            },
        )
    for path in ("", "/detail", "/trace", "/plan", "/results"):
        call("GET", f"/api/jobs/{job}{path}")
    call("GET", "/api/jobs")
    return job, bodies


def assert_nowhere(orch, bodies, caplog, tmp_path):
    for b in bodies:
        assert TOKEN not in b
    for f in every_file_under(tmp_path):  # SQLite file, traces, published datasets, code
        leaked = TOKEN.encode() in f.read_bytes()
        assert not leaked, f"token in {f.name}"
    for table in ("jobs", "steps", "recordings", "connectors", "approvals"):
        for row in orch.conn.execute(f"SELECT * FROM {table}"):
            assert all(TOKEN not in str(v) for v in tuple(row)), table
    assert TOKEN not in caplog.text


def test_token_never_in_database_responses_files_or_logs(orch, vendor_factory, caplog, tmp_path):
    caplog.set_level(logging.DEBUG)
    api = TestClient(create_app(orch))
    job, bodies = run_api_job(api)
    assert orch.get_job(job)["state"] == "READY"
    assert vendor_factory.calls == [("https://api.calendly.com", TOKEN)]  # handed to the guard
    assert_nowhere(orch, bodies, caplog, tmp_path)


def test_token_never_leaks_from_a_failed_job_trace(make_orchestrator, recordings, caplog, tmp_path):
    caplog.set_level(logging.DEBUG)
    orch = make_orchestrator(
        VendorFactory(recordings, [Fault("/organization_memberships", page=2, status=500)])
    )
    api = TestClient(create_app(orch))
    job, bodies = run_api_job(api)
    assert orch.get_job(job)["state"] == "FAILED"
    assert (orch.deps.data_dir / "traces" / f"{job}.json").exists()
    assert_nowhere(orch, bodies, caplog, tmp_path)


def test_token_is_dropped_when_the_job_ends(orch):
    api = TestClient(create_app(orch))
    job, _ = run_api_job(api)
    assert orch.get_job(job)["state"] == "READY"
    assert orch.tokens.get(job) is None
    assert orch.get_job(job)["token_status"] == "connected"  # status stays; the token is gone


def test_token_store_keeps_tokens_per_job_and_hides_them():
    from app.tokens import TokenStore

    store = TokenStore()
    store.put("job_a", TOKEN)
    assert store.get("job_a") == TOKEN and store.get("job_b") is None
    assert TOKEN not in repr(store) and TOKEN not in str(vars(store))
    store.drop("job_a")
    assert store.get("job_a") is None
