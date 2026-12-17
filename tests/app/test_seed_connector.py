"""Escalation backup: a hand-corrected profile saved as an approved connector (scripts/)."""

import json

import httpx
import pytest

import app.orchestrator as orchestrator_module
from app.states import JobState
from scripts.seed_connector import SeedError, seed

from .conftest import FIX, TOKEN, calendly_profile, docs_handler

PROFILE = FIX / "calendly_profile.json"


def _seed(orch, profile=PROFILE, handler=docs_handler) -> str:
    return seed(
        orch.conn,
        orch.deps.data_dir,
        httpx.Client(transport=httpx.MockTransport(handler)),
        profile,
    )


@pytest.fixture
def no_model(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("the model was called")

    monkeypatch.setattr(orchestrator_module, "extract", refuse)
    monkeypatch.setattr(orchestrator_module, "repair", refuse)


def test_seed_saves_a_ready_connector_bound_to_its_hash(orch):
    job = _seed(orch)
    assert orch.get_job(job)["state"] == JobState.READY
    assert orch.valid_approvals(job) == {"plan", "results"}
    detail = orch.detail(job)
    assert detail["source"] == "engineer-corrected"
    assert detail["content_hash"] == orch.current_hash(job)
    assert detail["model_usage"]["input_tokens"] == 0
    assert (orch.deps.data_dir / "jobs" / job / "connector.py").read_text() == detail["code"]


def test_the_seeded_record_is_not_listed_as_a_build(orch):
    _seed(orch)
    assert orch.list_jobs() == []


def test_seeding_twice_keeps_one_connector(orch):
    assert _seed(orch) == _seed(orch)
    assert orch.conn.execute("SELECT COUNT(*) FROM connectors").fetchone()[0] == 1


def test_a_later_job_reuses_it_with_no_model_call_and_both_approvals(orch, no_model):
    _seed(orch)
    job = orch.create_job("Calendly", None)
    orch.build(job)
    assert orch.get_job(job)["state"] == JobState.AWAITING_PLAN_APPROVAL
    assert orch.plan(job)["notice"] == "Using the approved Calendly connector"
    assert orch.valid_approvals(job) == set()  # the seed's approvals don't carry over
    assert orch.detail(job)["source"] == "engineer-corrected"

    orch.submit_token(job, TOKEN)
    content_hash = orch.plan(job)["content_hash"]
    orch.approve_plan(job, "approve", content_hash)
    orch.run_test(job)
    orch.approve_results(job, "approve", content_hash, {"kind": "unsure"}, None)
    assert orch.get_job(job)["state"] == JobState.READY
    assert [j["id"] for j in orch.list_jobs()] == [job]
    sources = orch.conn.execute("SELECT source FROM connectors ORDER BY id").fetchall()
    assert [r["source"] for r in sources] == ["engineer-corrected"] * 2


def test_an_unverifiable_profile_is_refused(orch, tmp_path):
    profile = calendly_profile()
    profile["steps"][0]["path"] = "/made_up"
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(profile))
    with pytest.raises(SeedError):
        _seed(orch, profile=bad)
    assert orch.conn.execute("SELECT COUNT(*) FROM connectors").fetchone()[0] == 0


def test_no_spec_means_nothing_is_saved(orch):
    with pytest.raises(SeedError):
        _seed(orch, handler=lambda r: httpx.Response(404))
    assert orch.conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0
