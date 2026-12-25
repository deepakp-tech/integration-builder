"""Sign-in, and that one customer can't list, read or change another's builds."""

import re

import pytest
from fastapi.testclient import TestClient

from app.api import app_factory, create_app
from app.auth import ACCOUNTS, MAX_FAILURES, SESSION_SECONDS, Auth, TooManyAttempts
from app.orchestrator import DEFAULT_TENANT
from tests.app.test_reuse import ready_job

NORTHWIND, ALDER = ACCOUNTS["NORTHWIND_PASSWORD"], ACCOUNTS["ALDER_PASSWORD"]
PASSWORD = {NORTHWIND.email: "northwind-test-pw", ALDER.email: "alder-test-pw-1"}


@pytest.fixture
def app(orch):
    return create_app(orch, auth=Auth([(a, PASSWORD[a.email]) for a in (NORTHWIND, ALDER)]))


def signed_in(app, account) -> TestClient:
    client = TestClient(app)
    r = client.post(
        "/api/session", json={"email": account.email, "password": PASSWORD[account.email]}
    )
    assert r.status_code == 200 and r.json()["tenant_name"] == account.tenant_name
    return client


def job_routes(app) -> list[tuple[str, str]]:
    paths = app.openapi()["paths"]
    return [(m.upper(), p) for p, ops in paths.items() for m in ops if p.startswith("/api/jobs")]


def test_every_job_route_needs_sign_in(app):
    routes = job_routes(app)
    assert len(routes) >= 12
    for method, path in routes:
        r = TestClient(app).request(method, path.replace("{job_id}", "job_x"), json={})
        assert (r.status_code, r.json()["error"]["code"]) == (401, "signed_out"), path


def test_the_deployed_app_has_sign_in_on_and_health_open(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    for variable in ACCOUNTS:
        monkeypatch.delenv(variable, raising=False)
    client = TestClient(app_factory())
    assert client.get("/api/jobs").status_code == 401
    assert client.get("/api/health").json() == {"status": "ok"}
    # no password set: nobody gets in, not even with an empty one
    r = client.post("/api/session", json={"email": NORTHWIND.email, "password": ""})
    assert r.status_code == 401


def test_a_customer_sees_only_its_own_builds(app):
    priya, tom = signed_in(app, NORTHWIND), signed_in(app, ALDER)
    job = priya.post("/api/jobs", json={"app_name": "Calendly"}).json()["id"]
    assert [j["id"] for j in priya.get("/api/jobs").json()["jobs"]] == [job]
    assert tom.get("/api/jobs").json()["jobs"] == []


def test_another_customers_build_looks_missing_on_every_route(app):
    priya, tom = signed_in(app, NORTHWIND), signed_in(app, ALDER)
    job = priya.post("/api/jobs", json={"app_name": "Calendly"}).json()["id"]
    bodies = {
        "token": {"token": "tok-12345678"},
        "plan": {"decision": "approve", "content_hash": "x"},
        "results": {"decision": "approve", "content_hash": "x"},
    }
    for method, path in job_routes(app):
        if "{job_id}" not in path:
            continue
        body = bodies.get(path.rsplit("/", 1)[1], {})
        r = tom.request(method, path.replace("{job_id}", job), json=body)
        missing = tom.request(method, path.replace("{job_id}", "job_none"), json=body)
        assert r.status_code == 404, path
        assert r.json() == missing.json(), path
    assert priya.get(f"/api/jobs/{job}").json()["token_status"] == "missing"


def test_one_customers_approval_is_not_reused_by_another(orch):
    ready_job(orch)  # approved by the default customer
    for tenant, reused in (("alder-health", False), (DEFAULT_TENANT, True)):
        job = orch.create_job("Calendly", None, tenant)
        orch.build(job)
        assert (orch.plan(job)["notice"] is not None) is reused


def test_sign_out_ends_the_session_itself(app):
    client = signed_in(app, NORTHWIND)
    cookie = client.cookies["session"]
    client.post("/api/session/end")
    stale = TestClient(app, cookies={"session": cookie})
    assert stale.get("/api/jobs").status_code == 401


def test_the_cookie_is_hidden_from_scripts_and_secure_behind_https(app):
    r = TestClient(app).post(
        "/api/session",
        json={"email": NORTHWIND.email, "password": PASSWORD[NORTHWIND.email]},
        headers={"x-forwarded-proto": "https"},
    )
    flags = r.headers["set-cookie"]
    assert "HttpOnly" in flags and "Secure" in flags and re.search("samesite=lax", flags, re.I)


def test_wrong_details_are_limited_and_sessions_expire():
    now = [0.0]
    auth = Auth([(NORTHWIND, "right-password")], clock=lambda: now[0])
    session, _ = auth.sign_in(" PRIYA@northwind.example ", "right-password")
    for _ in range(MAX_FAILURES):
        assert auth.sign_in(NORTHWIND.email, "wrong") is None
    with pytest.raises(TooManyAttempts):
        auth.sign_in(NORTHWIND.email, "right-password")
    now[0] = 301
    assert auth.sign_in(NORTHWIND.email, "right-password")
    now[0] = SESSION_SECONDS + 1
    assert auth.account(session) is None


def test_short_passwords_leave_the_account_closed(monkeypatch):
    monkeypatch.setenv("NORTHWIND_PASSWORD", "short")
    monkeypatch.delenv("ALDER_PASSWORD", raising=False)
    assert Auth.from_env().sign_in(NORTHWIND.email, "short") is None
