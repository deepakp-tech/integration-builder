"""API per docs/api.md: end to end from create job to READY, plus error shapes."""

import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from tests.app.conftest import TOKEN

JOB_KEYS = {
    "id",
    "app_name",
    "sample",
    "docs_url",
    "state",
    "message",
    "next_step",
    "token_status",
    "steps",
    "usage",
    "reads",
    "faults",
    "created_at",
    "updated_at",
}


@pytest.fixture
def api(orch) -> TestClient:
    return TestClient(create_app(orch))


def create(api) -> str:
    r = api.post("/api/jobs", json={"app_name": "Calendly", "docs_url": None})
    assert r.status_code == 201, r.text
    body = r.json()
    assert set(body) == JOB_KEYS
    assert body["state"] == "INGESTING"  # the build runs after the response
    assert body["token_status"] == "missing"
    return body["id"]


def test_end_to_end_create_job_to_ready(api, vendor_factory):
    job = create(api)
    j = api.get(f"/api/jobs/{job}").json()
    assert j["state"] == "AWAITING_PLAN_APPROVAL" and j["message"] and j["next_step"]

    r = api.post(f"/api/jobs/{job}/token", json={"token": TOKEN})
    assert r.status_code == 200 and r.json() == {"token_status": "connected"}

    plan = api.get(f"/api/jobs/{job}/plan").json()
    assert plan["content_hash"].startswith("sha256:")
    assert "Nothing will be changed" in plan["summary"]
    assert [e["name"] for e in plan["entities"]] == ["members", "invitations", "scheduled_events"]
    assert plan["capabilities"]["usage_is_proxy"] is True
    assert vendor_factory.calls == []

    r = api.post(f"/api/jobs/{job}/connection-test", json={})
    assert r.status_code == 200 and r.json()["token_role"] == "admin"
    assert all(e.tag == "connection_test" for e in vendor_factory.exchanges())

    r = api.post(
        f"/api/jobs/{job}/approvals/plan",
        json={"decision": "approve", "content_hash": plan["content_hash"]},
    )
    assert r.status_code == 200, r.text
    assert r.json()["job_state"] == "TESTING" and r.json()["kind"] == "plan"
    assert api.get(f"/api/jobs/{job}").json()["state"] == "AWAITING_RESULTS_APPROVAL"

    res = api.get(f"/api/jobs/{job}/results").json()
    assert res["content_hash"] == plan["content_hash"]
    assert res["run_metadata"]["coverage"] == "full"
    assert res["counts"]["members"] == 3
    assert res["people"] == {"members": 3, "pending_invitations": 2}
    assert res["mappings"] and res["preview"] and res["checks"]
    assert len(res["faults"]) == 5 and all(f["result"] == "passed" for f in res["faults"])

    r = api.post(
        f"/api/jobs/{job}/approvals/results",
        json={
            "decision": "approve",
            "content_hash": plan["content_hash"],
            "expected_count": {"kind": "range", "min": 2, "max": 4},  # members only
            "acknowledgment": None,
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["job_state"] == "READY" and r.json()["count_check"] == "match"
    assert api.get(f"/api/jobs/{job}").json()["state"] == "READY"

    detail = api.get(f"/api/jobs/{job}/detail").json()
    assert detail["job"]["state"] == "READY"
    assert [s["name"] for s in detail["steps"]][0] == "ingest"
    assert detail["code"].startswith('"""') and "from ce_runtime" in detail["code"]
    assert detail["content_hash"] == plan["content_hash"]
    assert [a["kind"] for a in detail["approvals"]] == ["plan", "results"]
    assert set(detail["model_usage"]) == {"input_tokens", "output_tokens", "cost_usd"}
    assert any(q["technical"]["path"] == "/users/me" for q in detail["requests"])

    listing = api.get("/api/jobs").json()
    assert [x["id"] for x in listing["jobs"]] == [job]


def test_errors_use_the_documented_shape(api):
    r = api.get("/api/jobs/job_nope")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    job = create(api)
    r = api.get(f"/api/jobs/{job}/results")
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_ready"
    r = api.post(
        f"/api/jobs/{job}/approvals/plan",
        json={"decision": "approve", "content_hash": "sha256:" + "0" * 64},
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "hash_mismatch"
    r = api.get(f"/api/jobs/{job}/trace")
    assert r.status_code == 404 and r.json()["error"]["code"] == "no_trace"
    r = api.post("/api/jobs", json={"docs_url": None})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    for bad in ("", "   ", "has space", "x" * 5000):
        r = api.post(f"/api/jobs/{job}/token", json={"token": bad})
        assert r.status_code == 422 and r.json()["error"]["code"] == "token_invalid_format"


def test_count_mismatch_without_acknowledgment_is_422(api):
    job = create(api)
    api.post(f"/api/jobs/{job}/token", json={"token": TOKEN})
    h = api.get(f"/api/jobs/{job}/plan").json()["content_hash"]
    api.post(f"/api/jobs/{job}/approvals/plan", json={"decision": "approve", "content_hash": h})
    body = {
        "decision": "approve",
        "content_hash": h,
        "expected_count": {"kind": "exact", "value": 50},
        "acknowledgment": None,
    }
    r = api.post(f"/api/jobs/{job}/approvals/results", json=body)
    assert r.status_code == 422 and r.json()["error"]["code"] == "count_mismatch"
    body["acknowledgment"] = "Half the team left."
    r = api.post(f"/api/jobs/{job}/approvals/results", json=body)
    assert r.status_code == 200 and r.json()["count_check"] == "mismatch_acknowledged"


def test_trace_downloads_as_an_attachment(api):
    r = api.post("/api/jobs", json={"app_name": "Nonexistent App", "docs_url": None})
    job = r.json()["id"]
    assert api.get(f"/api/jobs/{job}").json()["state"] == "NEEDS_SPEC"
    r = api.get(f"/api/jobs/{job}/trace")
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"]
    assert r.json()["state"] == "NEEDS_SPEC"


def test_illegal_action_is_409_invalid_transition(api):
    r = api.post("/api/jobs", json={"app_name": "Nonexistent App", "docs_url": None})
    job = r.json()["id"]
    r = api.post(
        f"/api/jobs/{job}/approvals/plan",
        json={"decision": "approve", "content_hash": "sha256:" + "0" * 64},
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] in {"invalid_transition", "not_ready"}
