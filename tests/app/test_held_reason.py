"""A job held or quarantined by a data check keeps the reason: which check, which entity and a
plain message, in the failure report, GET .../detail and trace.json. No record values."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from tests.app.conftest import VendorFactory, record, to_plan
from tests.runtime.conftest import Vendor, load


def run_test(orch, job):
    orch.approve_plan(job, "approve", orch.plan(job)["content_hash"])
    orch.run_test(job)


def everywhere(orch, job):
    """The reason as stored, as Job detail shows it and as the trace carries it."""
    stored = orch.conn.execute("SELECT failure_json FROM jobs WHERE id=?", (job,)).fetchone()[0]
    api = TestClient(create_app(orch))
    detail = api.get(f"/api/jobs/{job}/detail").json()
    trace = api.get(f"/api/jobs/{job}/trace")
    assert trace.status_code == 200, trace.text
    return json.loads(stored), detail, trace.json()


def quarantined_orch(make_orchestrator, tmp_path):
    body = load("invitations")
    for row in body["collection"]:
        row.pop("uri")  # the mapping needs it: the vendor changed shape
    vendor = Vendor()
    vendor.on(lambda r: r.url.path.endswith("/invitations"), httpx.Response(200, json=body))
    return make_orchestrator(VendorFactory(record(tmp_path / "rec_quarantine", vendor)))


def test_a_quarantined_run_names_the_check_and_entity(make_orchestrator, tmp_path):
    orch = quarantined_orch(make_orchestrator, tmp_path)
    job = to_plan(orch)
    run_test(orch, job)
    assert orch.get_job(job)["state"] == "HELD_FOR_REVIEW"
    stored, detail, trace = everywhere(orch, job)
    first = stored["reasons"][0]
    assert first["check"] == "required_field" and first["entity"] == "invitations"
    assert "$.uri" in first["message"]
    assert detail["hold"] == trace["failure"]["reasons"] == stored["reasons"]
    assert trace["reason"] == "data_check_failed" and trace["state"] == "HELD_FOR_REVIEW"


@pytest.mark.parametrize(
    "name,detail_text,entity",
    [
        ("provenance", "email someone@example.com; source_user_id ABC123", "people"),
        ("pagination", "/organization_memberships?page_token=SECRETCURSOR", "members"),
        ("counts", "members: 3 seen in bodies, 2 kept by the run", "members"),
    ],
)
def test_a_failed_check_is_recorded_without_record_values(
    orch, monkeypatch, name, detail_text, entity
):
    import harness.assertions as a

    monkeypatch.setattr(a, f"check_{name}", lambda *_: a.Check(name, False, detail_text, (entity,)))
    job = to_plan(orch)
    run_test(orch, job)
    stored, detail, trace = everywhere(orch, job)
    assert [(r["check"], r["entity"]) for r in detail["hold"]] == [(name, entity)]
    assert detail["hold"][0]["message"]
    text = json.dumps([stored, detail["hold"], trace])
    for value in ("someone@example.com", "ABC123", "SECRETCURSOR"):
        assert value not in text


def test_the_admin_message_stays_plain(make_orchestrator, tmp_path):
    orch = quarantined_orch(make_orchestrator, tmp_path)
    job = to_plan(orch)
    run_test(orch, job)
    body = orch.get_job(job)
    assert body["message"] == "Some test checks didn't pass, so nothing was published."
    assert body["next_step"] == "A CloudEagle engineer will review it."


def test_hold_is_null_for_a_job_that_is_not_held(orch):
    job = to_plan(orch)
    assert orch.detail(job)["hold"] is None
    run_test(orch, job)
    assert orch.detail(job)["hold"] is None
