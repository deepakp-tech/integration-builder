"""Verification failure: one repair call, then plan approval or NEEDS_REVIEW with a trace."""

import copy
import json

import pytest

from builder import extract as ex
from builder.profile import SCHEMA_PATH
from builder.retrieve import retrieve
from builder.shapes import build_shapes
from builder.spec_index import SpecIndex, parse
from builder.verify import verify
from model.providers.fake import FakeProvider
from tests.app.conftest import SPEC, TOKEN, calendly_profile, to_plan

SCHEMA = json.loads(SCHEMA_PATH.read_text())


def record_models(directory, repaired):
    index = SpecIndex(parse(SPEC))
    shapes = build_shapes(retrieve(index))
    broken = calendly_profile()
    row = next(
        r
        for r in broken["mappings"]["User"]
        if r["step"] == "invitations" and r["target"] == "source_user_id"
    )
    row["source"] = "$.user"
    failed = [c for c in verify(broken, index).checks if not c.ok]
    fake = FakeProvider(directory)
    fake.save(ex.build_prompt(shapes), SCHEMA, broken, 100, 10)
    fake.save(
        ex.build_repair_prompt(shapes, broken, failed),
        SCHEMA,
        repaired or copy.deepcopy(broken),
        200,
        20,
    )


@pytest.fixture
def calls(monkeypatch):
    seen = []
    real = ex.complete_structured
    monkeypatch.setattr(ex, "complete_structured", lambda *a: seen.append(a) or real(*a))
    return seen


def test_a_successful_repair_reaches_plan_approval(orch, tmp_path, monkeypatch, calls):
    record_models(tmp_path / "models", calendly_profile())
    monkeypatch.setenv("FAKE_RECORDINGS_DIR", str(tmp_path / "models"))
    job = to_plan(orch)
    assert orch.get_job(job)["state"] == "AWAITING_PLAN_APPROVAL"
    assert len(calls) == 2
    assert [s["name"] for s in orch.detail(job)["steps"]] == [
        "ingest",
        "profiling",
        "verifying",
        "repairing",
        "verifying",
        "rendering",
    ]
    assert orch.detail(job)["model_usage"]["input_tokens"] == 300  # both calls counted


def test_a_failed_repair_needs_review_with_a_trace(
    orch, tmp_path, monkeypatch, calls, vendor_factory
):
    record_models(tmp_path / "models", None)  # the repair changes nothing
    monkeypatch.setenv("FAKE_RECORDINGS_DIR", str(tmp_path / "models"))
    job = to_plan(orch, token=None)
    row = orch.get_job(job)
    assert row["state"] == "NEEDS_REVIEW" and row["message"] and row["next_step"]
    assert len(calls) == 2  # exactly one repair
    trace = orch.trace(job)
    assert trace["state"] == "NEEDS_REVIEW" and trace["reason"] == "unverified_config"
    assert any(c["target"] == "$.user" for c in trace["failure"]["failed_checks"])
    assert vendor_factory.calls == []
    orch.submit_token(job, TOKEN)
    assert orch.tokens.get(job) is None  # nothing will use it, so it is not kept
