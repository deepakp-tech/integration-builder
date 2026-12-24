"""One-click demo sign-in: off by default, and as separate as password sign-in when on."""

import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.auth import ACCOUNTS, SESSION_SECONDS, Auth


@pytest.fixture
def make(orch, monkeypatch):
    """The app as configured from the environment, with both password variables empty."""
    for variable in ACCOUNTS:
        monkeypatch.setenv(variable, "")

    def _make(value: str | None):
        if value is None:
            monkeypatch.delenv("DEMO_ACCESS", raising=False)
        else:
            monkeypatch.setenv("DEMO_ACCESS", value)
        return create_app(orch, auth=Auth.from_env())

    return _make


def enter(app, customer: str) -> TestClient:
    client = TestClient(app)
    r = client.post("/api/session/demo", json={"customer": customer})
    assert r.status_code == 200 and r.json()["tenant_id"] == customer
    return client


def test_demo_sign_in_starts_a_normal_session_without_passwords(make):
    app = make("true")
    assert TestClient(app).get("/api/session/options").json() == {"demo_access": True}
    for customer, name in (("northwind", "Priya Sharma"), ("alder-health", "Tom Reyes")):
        client = enter(app, customer)
        assert client.get("/api/session").json()["name"] == name
        assert client.get("/api/jobs").status_code == 200
        client.post("/api/session/end")
        assert client.get("/api/jobs").status_code == 401


def test_the_demo_cookie_has_the_same_protection(make):
    r = TestClient(make("true")).post(
        "/api/session/demo",
        json={"customer": "northwind"},
        headers={"x-forwarded-proto": "https"},
    )
    flags = r.headers["set-cookie"]
    assert "HttpOnly" in flags and "Secure" in flags and f"Max-Age={SESSION_SECONDS}" in flags


@pytest.mark.parametrize("value", [None, "", "false", "1", "True", "TRUE", " true"])
def test_anything_but_true_leaves_it_off(make, value):
    client = TestClient(make(value))
    assert client.get("/api/session/options").json() == {"demo_access": False}
    r = client.post("/api/session/demo", json={"customer": "northwind"})
    assert r.status_code == 404 and "set-cookie" not in r.headers
    assert client.get("/api/jobs").status_code == 401


def test_an_unknown_customer_is_not_found(make):
    client = TestClient(make("true"))
    for customer in ("nobody", "", "default"):
        r = client.post("/api/session/demo", json={"customer": customer})
        assert r.status_code == 404 and "set-cookie" not in r.headers


def test_demo_customers_stay_separate(make):
    app = make("true")
    priya, tom = enter(app, "northwind"), enter(app, "alder-health")
    job = priya.post("/api/jobs", json={"app_name": "Calendly"}).json()["id"]
    assert [j["id"] for j in priya.get("/api/jobs").json()["jobs"]] == [job]
    assert tom.get("/api/jobs").json()["jobs"] == []
    for path in ("", "/plan", "/results", "/detail", "/trace"):
        assert tom.get(f"/api/jobs/{job}{path}").status_code == 404, path
