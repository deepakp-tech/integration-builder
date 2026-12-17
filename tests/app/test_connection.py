"""Connection test: allowed before plan approval, only /users/me and the caller's own membership,
every request tagged ``connection_test``; returns the token role and a plain message."""

import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.orchestrator import NotReady, TooManyConnectionTests
from harness.faults import Fault
from tests.app.conftest import MEMBERS, TOKEN, VendorFactory, record, to_plan
from tests.runtime.conftest import load

ME = load("users_me")["resource"]


def test_connection_test_reports_admin_before_plan_approval(orch, vendor_factory):
    job = to_plan(orch)
    out = orch.connection_test(job)
    assert out["ok"] is True
    assert out["token_role"] == "admin"  # the synthetic caller is the organization owner
    assert out["message"] and "admin" in out["message"]
    assert out["technical"]["path"] == "/users/me"
    assert orch.get_job(job)["state"] == "AWAITING_PLAN_APPROVAL"  # no approval needed or made
    assert orch.valid_approvals(job) == set()


def test_connection_test_makes_only_the_two_lookups_tagged(orch, vendor_factory):
    job = to_plan(orch)
    orch.connection_test(job)
    ex = vendor_factory.exchanges()
    assert [(e.method, e.path) for e in ex] == [("GET", "/users/me"), ("GET", MEMBERS)]
    assert all(e.tag == "connection_test" for e in ex)
    assert "user=" in ex[1].query  # the caller's own membership, not the member list


def test_connection_test_reports_a_regular_user(make_orchestrator, tmp_path):
    recordings = record(tmp_path / "rec_user", me_role="user")
    orch = make_orchestrator(VendorFactory(recordings))
    job = to_plan(orch)
    out = orch.connection_test(job)
    assert out["ok"] is True and out["token_role"] == "user"
    assert "admin" in out["next_step"].lower() or "partial" in out["message"].lower()


def test_connection_test_with_a_rejected_token(make_orchestrator, recordings):
    factory = VendorFactory(recordings, [Fault("/users/me", page=1, status=401, times=None)])
    orch = make_orchestrator(factory)
    job = to_plan(orch)
    out = orch.connection_test(job)
    assert out["ok"] is False and out["token_role"] is None  # unknown, never "user"
    assert out["technical"]["status"] == 401
    assert "401" not in out["message"]
    assert orch.get_job(job)["token_status"] == "rejected"
    assert orch.tokens.get(job) is None


def test_connection_test_without_a_token_sends_nothing(orch, vendor_factory):
    job = to_plan(orch, token=None)
    out = orch.connection_test(job)
    assert out["ok"] is False and out["token_role"] is None
    assert vendor_factory.calls == []


def test_connection_test_before_the_plan_needs_only_a_token(orch, vendor_factory):
    job = orch.create_job("Calendly", None)
    orch.submit_token(job, TOKEN)
    out = orch.connection_test(job)
    assert out["ok"] is True and out["token_role"] == "admin"
    ex = vendor_factory.exchanges()
    assert [(e.method, e.path) for e in ex] == [("GET", "/users/me"), ("GET", MEMBERS)]
    assert all(e.tag == "connection_test" for e in ex)
    assert orch.get_job(job)["state"] == "INGESTING"
    orch.build(job)  # the build is unaffected
    assert orch.get_job(job)["state"] == "AWAITING_PLAN_APPROVAL"


def test_connection_test_before_the_plan_without_a_token_sends_nothing(orch, vendor_factory):
    job = orch.create_job("Calendly", None)
    out = orch.connection_test(job)
    assert out["ok"] is False and out["token_role"] is None
    assert vendor_factory.calls == []


@pytest.mark.parametrize(
    "app_name,docs_url",
    [("Some Other App", None), ("Calendly", "https://docs.example.com/openapi.json")],
)
def test_no_token_leaves_for_an_app_that_is_not_clearly_calendly(
    orch, vendor_factory, app_name, docs_url
):
    job = orch.create_job(app_name, docs_url)
    orch.submit_token(job, TOKEN)
    out = orch.connection_test(job)
    assert out["ok"] is False and out["token_role"] is None and out["technical"] is None
    assert vendor_factory.calls == []


def test_connection_test_on_a_finished_job_is_refused(orch, vendor_factory):
    job = orch.create_job("Nonexistent App", None)
    orch.build(job)
    with pytest.raises(NotReady):
        orch.connection_test(job)
    assert vendor_factory.calls == []


def test_connection_test_over_the_api(orch, vendor_factory):
    api = TestClient(create_app(orch))
    job = to_plan(orch)
    r = api.post(f"/api/jobs/{job}/connection-test", json={})
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"ok", "token_role", "message", "next_step", "technical"}
    assert body["ok"] is True and body["token_role"] == "admin"
    assert TOKEN not in r.text
    assert api.get(f"/api/jobs/{job}").json()["state"] == "AWAITING_PLAN_APPROVAL"
    tables = [t[0] for t in orch.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    for table in tables:  # the connection test stores no token anywhere
        for row in orch.conn.execute(f"SELECT * FROM {table}"):
            assert all(TOKEN not in str(v) for v in tuple(row)), table
    assert TOKEN not in api.get(f"/api/jobs/{job}/detail").text


def test_connection_test_steps_and_detail_show_the_tag(orch):
    job = to_plan(orch)
    orch.connection_test(job)
    detail = orch.detail(job)
    assert [s["name"] for s in detail["steps"]][-1] == "connection_test"
    assert [q["tag"] for q in detail["requests"]] == ["connection_test", "connection_test"]
    assert all(q["technical"]["method"] == "GET" for q in detail["requests"])


def test_connection_tests_do_not_count_toward_the_step_budget(make_orchestrator, vendor_factory):
    orch = make_orchestrator(vendor_factory, max_steps=7)  # the full flow uses exactly 7 steps
    job = to_plan(orch)
    for _ in range(5):
        assert orch.connection_test(job)["ok"] is True
    h = orch.plan(job)["content_hash"]
    orch.approve_plan(job, "approve", h)
    orch.run_test(job)
    out = orch.approve_results(job, "approve", h, {"kind": "exact", "value": 3}, None)
    assert out["job_state"] == "READY"


def test_connection_tests_are_capped_at_five_per_job(orch, vendor_factory):
    job = to_plan(orch)
    for _ in range(5):
        orch.connection_test(job)
    sent = len(vendor_factory.exchanges())
    with pytest.raises(TooManyConnectionTests) as e:
        orch.connection_test(job)
    assert "5" in e.value.message or "five" in e.value.message
    assert len(vendor_factory.exchanges()) == sent  # refused: nothing sent
    assert orch.get_job(job)["state"] == "AWAITING_PLAN_APPROVAL"
    api = TestClient(create_app(orch))
    r = api.post(f"/api/jobs/{job}/connection-test", json={})
    assert r.status_code == 429 and r.json()["error"]["code"] == "too_many_connection_tests"
    assert r.json()["error"]["message"]


def test_token_role_is_unknown_for_apps_other_than_calendly(recordings):
    from app.connection import check_token
    from ce_runtime.client import Client
    from tests.app.conftest import calendly_profile

    profile = calendly_profile()
    profile["base_url"] = "https://api.example.com"
    client = Client.for_vendor("https://api.calendly.com", mode="replay", recordings_dir=recordings)
    res = check_token(profile, client)
    assert res.token_role is None and res.outcome == "unknown"
    assert res.requests == []  # nothing sent for an app we can't judge
