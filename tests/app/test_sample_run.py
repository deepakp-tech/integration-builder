"""The reviewer's sample run: Calendly's answers are invented, everything else is the real thing."""

import time

import httpx
import pytest
from fastapi.testclient import TestClient

import app.orchestrator as orchestrator_module
from app.api import create_app
from app.auth import Auth
from app.orchestrator import BACKUP_PROFILES, DEFAULT_TENANT, SampleTakesNoKey
from app.sample_calendly import ACTIVE, API, INVITED, MEMBERS, SAMPLE_KEY, sample_vendor_client
from app.store import connect, init_db
from app.tokens import TokenStore
from ce_runtime.egress import EgressBlocked, EgressTransport
from scripts.seed_connector import seed

from .conftest import TOKEN, WINDOW, docs_handler, to_plan
from .test_backup import answer, busy
from .test_demo_access import enter
from .test_reuse import ready_job

REAL_KEY = "tok-REAL-9f31c77ab2"


@pytest.fixture
def orch(make_orchestrator, vendor_factory):
    """As deployed: the hand-checked backup is on, and the window ends today."""
    orch = make_orchestrator(vendor_factory, backup_profiles=BACKUP_PROFILES)
    orch.deps.window, orch.deps.clock = None, time.time
    return orch


@pytest.fixture
def no_network(monkeypatch):
    def refuse(self, request):
        raise AssertionError(f"a request tried to leave: {request.url}")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", refuse)


@pytest.fixture
def client(orch):
    return enter(create_app(orch, auth=Auth([], demo=True)), "priya")


def planned(orch, tenant=DEFAULT_TENANT) -> str:
    job = orch.create_job("Calendly", None, tenant, sample=True)
    orch.build(job)
    return job


def finish(orch, job) -> None:
    h = orch.plan(job)["content_hash"]
    orch.approve_plan(job, "approve", h)
    orch.run_test(job)
    orch.approve_results(job, "approve", h, {"kind": "exact", "value": MEMBERS}, None)
    assert orch.get_job(job)["state"] == "READY"


def test_it_goes_live_with_both_approvals(client, vendor_factory, no_network):
    made = client.post("/api/jobs", json={"app_name": "Calendly", "sample": True})
    assert made.status_code == 201
    url = f"/api/jobs/{made.json()['id']}"
    job = client.get(url).json()
    assert (job["sample"], job["state"]) == (True, "AWAITING_PLAN_APPROVAL")
    assert job["token_status"] == "connected"
    assert client.post(f"{url}/connection-test", json={}).json()["token_role"] == "admin"
    plan = client.get(f"{url}/plan").json()
    assert plan["notice"] is None  # the model wrote it
    ok = {"decision": "approve", "content_hash": plan["content_hash"]}

    early = client.post(f"{url}/approvals/results", json=ok)
    assert early.status_code == 409  # neither approval can be skipped
    client.post(f"{url}/approvals/plan", json=ok)
    assert client.get(url).json()["state"] == "AWAITING_RESULTS_APPROVAL"

    results = client.get(f"{url}/results").json()
    assert results["people"] == {"members": 24, "pending_invitations": 2}
    assert (MEMBERS, INVITED, ACTIVE) == (24, 2, 18)
    assert results["usage"]["people"] == 18
    assert results["run_metadata"]["coverage"] == "full"
    assert [f["result"] for f in results["faults"]] == ["passed"] * 5

    wrong = {**ok, "expected_count": {"kind": "exact", "value": 90}}
    assert client.post(f"{url}/approvals/results", json=wrong).status_code == 422
    right = {**ok, "expected_count": {"kind": "exact", "value": 24}}
    assert client.post(f"{url}/approvals/results", json=right).json()["job_state"] == "READY"
    assert client.get(url).json()["message"] == "Your Calendly sample run is finished."
    kinds = [a["kind"] for a in client.get(f"{url}/detail").json()["approvals"]]
    assert kinds == ["plan", "results"]
    assert vendor_factory.calls == []


def test_the_published_file_says_it_is_a_sample(orch):
    job = planned(orch)
    finish(orch, job)
    assert orch.published(job)["sample"] is True


def test_a_real_job_never_uses_the_sample_client(orch, vendor_factory, monkeypatch):
    def refuse(*_):
        raise AssertionError("a real job used the sample account")

    monkeypatch.setattr(orchestrator_module, "sample_vendor_client", refuse)
    job = to_plan(orch, token=SAMPLE_KEY)  # the stored flag decides, not the key's text
    assert orch.get_job(job)["sample"] is False
    orch.connection_test(job)
    orch.approve_plan(job, "approve", orch.plan(job)["content_hash"])
    orch.run_test(job)
    assert [token for _, token in vendor_factory.calls] == [SAMPLE_KEY] * 2


def test_every_request_passes_the_guard_and_a_write_is_blocked(orch, tmp_path, monkeypatch):
    passed = []
    check = EgressTransport._check
    monkeypatch.setattr(
        EgressTransport, "_check", lambda self, r: (check(self, r), passed.append(r))[0]
    )
    job = planned(orch)
    orch.connection_test(job)
    orch.approve_plan(job, "approve", orch.plan(job)["content_hash"])
    orch.run_test(job)
    sent = orch.detail(job)["requests"]
    assert {q["tag"] for q in sent} == {"connection_test", "test_run"}
    assert len(passed) >= len(sent) > 10
    assert {(r.method, r.url.host) for r in passed} == {("GET", "api.calendly.com")}
    demo = orch.safety_demo(job)
    assert (demo["allowed"], demo["sent"]) == (False, False)

    client = sample_vendor_client(API, SAMPLE_KEY, tmp_path / "direct")
    for method, url in (("POST", f"{API}/users/me"), ("GET", "https://elsewhere.example/")):
        with pytest.raises(EgressBlocked):
            client.transport.handle_request(httpx.Request(method, url))
    assert client.transport.exchanges == []
    with pytest.raises(ValueError):
        sample_vendor_client("https://elsewhere.example", SAMPLE_KEY, tmp_path)


@pytest.mark.parametrize("hand_checked", [False, True])
@pytest.mark.parametrize("tenant", [DEFAULT_TENANT, "alder-health"])
def test_a_real_job_never_reuses_a_sample_connector(orch, monkeypatch, tenant, hand_checked):
    if hand_checked:
        answer(monkeypatch, busy())
    sample = planned(orch)
    assert (orch.detail(sample)["source"] == "engineer-corrected") is hand_checked
    if hand_checked:
        assert "checked by hand" in orch.plan(sample)["notice"]
    finish(orch, sample)
    job = orch.create_job("Calendly", None, tenant)
    orch.build(job)
    assert "reusing" not in [s["name"] for s in orch.get_job(job)["steps"]]


def test_a_sample_job_reuses_nothing(orch):
    orch.deps.window = WINDOW  # the recorded account the real job reads
    ready_job(orch)
    job = planned(orch)
    assert "reusing" not in [s["name"] for s in orch.get_job(job)["steps"]]
    assert orch.detail(job)["model_usage"]["input_tokens"] > 0


def test_seeding_still_saves_a_connector_after_a_sample_used_the_same_plan(orch, monkeypatch):
    answer(monkeypatch, busy())
    sample = planned(orch)
    finish(orch, sample)
    docs = httpx.Client(transport=httpx.MockTransport(docs_handler))
    assert seed(orch.conn, orch.deps.data_dir, docs) != sample
    job = to_plan(orch, token=None)
    assert "reusing" in [s["name"] for s in orch.get_job(job)["steps"]]


def test_a_submitted_key_is_refused_and_not_kept(client, orch, caplog):
    job = client.post("/api/jobs", json={"app_name": "Calendly", "sample": True}).json()["id"]
    r = client.post(f"/api/jobs/{job}/token", json={"token": REAL_KEY})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "sample_run")
    assert "doesn't need a key" in r.json()["error"]["message"]
    assert orch.tokens.get(job) == SAMPLE_KEY
    finish(orch, job)
    with pytest.raises(SampleTakesNoKey):
        orch.submit_token(job, REAL_KEY)
    assert orch.tokens.get(job) is None
    dump = "\n".join(orch.conn.iterdump())
    for text in (r.text, dump, caplog.text):
        assert REAL_KEY not in text
    assert SAMPLE_KEY not in dump and SAMPLE_KEY not in client.get(f"/api/jobs/{job}/detail").text


def test_it_carries_on_after_a_restart(orch, vendor_factory):
    job = planned(orch)
    orch.tokens = TokenStore()  # a restart empties memory
    assert orch.connection_test(job)["ok"] is True
    orch.tokens = TokenStore()
    finish(orch, job)
    assert vendor_factory.calls == []


def test_a_real_job_still_asks_for_a_key_after_a_restart(orch):
    job = to_plan(orch, token=TOKEN)
    orch.approve_plan(job, "approve", orch.plan(job)["content_hash"])
    orch.tokens = TokenStore()
    orch.run_test(job)
    assert orch.get_job(job)["state"] == "PAUSED_AUTH"


def test_it_is_only_for_admins_with_demo_access_on(orch):
    body = {"app_name": "Calendly", "sample": True}
    auth = Auth([], demo=True)
    app = create_app(orch, auth=auth)
    priya, mei = enter(app, "priya"), enter(app, "mei")
    assert mei.post("/api/jobs", json=body).status_code == 403
    assert priya.get("/api/session").json()["demo_access"] is True
    auth.demo = False
    assert priya.get("/api/session").json()["demo_access"] is False
    assert priya.post("/api/jobs", json=body).status_code == 404
    assert TestClient(create_app(orch)).post("/api/jobs", json=body).status_code == 404
    assert orch.list_jobs() == []


def test_any_other_app_or_link_is_ignored(client):
    sent = {"app_name": "Zoom", "docs_url": "https://docs.example/api", "sample": True}
    job = client.post("/api/jobs", json=sent).json()
    assert (job["app_name"], job["docs_url"], job["sample"]) == ("Calendly", None, True)
    real = client.post("/api/jobs", json={"app_name": "Calendly"}).json()
    assert real["sample"] is False


def test_jobs_from_an_older_database_are_real(tmp_path):
    conn = connect(tmp_path / "old.db")
    conn.execute(
        "CREATE TABLE jobs (id TEXT PRIMARY KEY, app_name TEXT NOT NULL, state TEXT NOT NULL)"
    )
    conn.execute("INSERT INTO jobs VALUES ('job_old', 'Calendly', 'READY')")
    init_db(conn)
    assert [r["sample"] for r in conn.execute("SELECT sample FROM jobs")] == [0]
