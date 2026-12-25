"""One-click demo sign-in, and what an employee account may not do."""

import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.auth import ACCOUNTS, SESSION_SECONDS, Auth
from tests.app.test_auth import job_routes

MEI = ACCOUNTS["MEI_PASSWORD"]


@pytest.fixture
def make(orch, monkeypatch):
    """The app as configured from the environment, with every password variable empty."""
    for variable in ACCOUNTS:
        monkeypatch.setenv(variable, "")

    def _make(value: str | None):
        if value is None:
            monkeypatch.delenv("DEMO_ACCESS", raising=False)
        else:
            monkeypatch.setenv("DEMO_ACCESS", value)
        return create_app(orch, auth=Auth.from_env())

    return _make


def enter(app, account: str) -> TestClient:
    client = TestClient(app)
    r = client.post("/api/session/demo", json={"account": account})
    assert r.status_code == 200
    return client


def offered(client: TestClient) -> bool:
    r = client.get("/api/session")
    assert (r.status_code, r.json()["error"]["code"]) == (401, "signed_out")
    return r.json()["error"]["details"]["demo_access"]


@pytest.mark.parametrize(
    ("account", "name", "role", "person_id"),
    [
        ("priya", "Priya Sharma", "admin", None),
        ("mei", "Mei Lin", "employee", "mei"),
        ("tom", "Tom Reyes", "admin", None),
    ],
)
def test_demo_sign_in_starts_a_normal_session_without_a_password(
    make, account, name, role, person_id
):
    app = make("true")
    assert offered(TestClient(app)) is True
    client = enter(app, account)
    me = client.get("/api/session").json()
    assert (me["name"], me["role"], me["person_id"]) == (name, role, person_id)
    client.post("/api/session/end")
    assert client.get("/api/session").status_code == 401


def test_the_demo_cookie_has_the_same_protection(make):
    r = TestClient(make("true")).post(
        "/api/session/demo", json={"account": "priya"}, headers={"x-forwarded-proto": "https"}
    )
    flags = r.headers["set-cookie"]
    assert "HttpOnly" in flags and "Secure" in flags and f"Max-Age={SESSION_SECONDS}" in flags


@pytest.mark.parametrize("value", [None, "", "false", "1", "True", "TRUE", " true"])
def test_anything_but_true_leaves_it_off(make, value):
    client = TestClient(make(value))
    assert offered(client) is False
    for account in ("priya", "mei", "tom"):
        r = client.post("/api/session/demo", json={"account": account})
        assert r.status_code == 404 and "set-cookie" not in r.headers


def test_an_unknown_account_is_not_found(make):
    client = TestClient(make("true"))
    for account in ("nobody", "", "northwind", MEI.email):
        r = client.post("/api/session/demo", json={"account": account})
        assert r.status_code == 404 and "set-cookie" not in r.headers


def test_an_employee_is_refused_on_every_job_route(make):
    app = make("true")
    job = enter(app, "priya").post("/api/jobs", json={"app_name": "Calendly"}).json()["id"]
    mei = enter(app, "mei")
    routes = job_routes(app)
    assert ("POST", "/api/jobs") in routes and len(routes) >= 12
    for method, path in routes:
        for job_id in (job, "job_none"):  # refused before saying whether the job exists
            r = mei.request(method, path.replace("{job_id}", job_id), json={"app_name": "Calendly"})
            assert (r.status_code, r.json()["error"]["code"]) == (403, "admins_only"), path
    assert len(enter(app, "priya").get("/api/jobs").json()["jobs"]) == 1


def test_an_employee_who_signs_in_with_a_password_is_refused_too(orch):
    client = TestClient(create_app(orch, auth=Auth([(MEI, "mei-test-password")])))
    r = client.post("/api/session", json={"email": MEI.email, "password": "mei-test-password"})
    assert r.json()["role"] == "employee"
    assert client.get("/api/jobs").status_code == 403


def test_demo_customers_stay_separate(make):
    app = make("true")
    priya, tom = enter(app, "priya"), enter(app, "tom")
    job = priya.post("/api/jobs", json={"app_name": "Calendly"}).json()["id"]
    assert [j["id"] for j in priya.get("/api/jobs").json()["jobs"]] == [job]
    assert tom.get("/api/jobs").json()["jobs"] == []
    for path in ("", "/plan", "/results", "/detail", "/trace"):
        assert tom.get(f"/api/jobs/{job}{path}").status_code == 404, path
