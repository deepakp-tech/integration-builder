"""When the model can't give a usable plan, a hand-checked one is used, and says so."""

import copy

import pytest

import app.orchestrator as orchestrator_module
from app.orchestrator import BACKUP_PROFILES
from app.plan_gaps import plan_gaps
from builder.extract import Extraction, ExtractionError
from builder.verify import verify
from model.adapter import ProviderError, Usage

from .conftest import calendly_profile

USAGE = Usage(provider="x", model="x", input_tokens=1, output_tokens=1, cost_usd=0, latency_ms=1)
HOST = "https://api.calendly.com"


def ids_only() -> dict:
    """What a live run returned on 25 Dec: every field real, most of them absent."""
    p = calendly_profile()
    p["mappings"]["User"] = p["mappings"]["User"][:1]
    p["mappings"]["UsageMetric"] = p["mappings"]["UsageMetric"][:1]
    return p


def other_host() -> dict:
    return {**calendly_profile(), "base_url": "https://attacker.example"}


def answer(monkeypatch, *results):
    calls = []

    def fake(shapes, index=None):
        out = results[min(len(calls), len(results) - 1)]
        calls.append(1)
        if isinstance(out, Exception):
            raise out
        return Extraction(copy.deepcopy(out), USAGE, verify(out, index))

    monkeypatch.setattr(orchestrator_module, "extract", fake)
    return calls


def busy() -> ExtractionError:
    e = ExtractionError("ProviderError: gemini returned HTTP 503")
    e.__cause__ = ProviderError("gemini returned HTTP 503")
    return e


def build(orch):
    job = orch.create_job("Calendly", None)
    orch.build(job)
    return job


def test_the_reference_plan_has_no_gaps():
    assert plan_gaps(calendly_profile(), HOST) == []


@pytest.mark.parametrize("bad", [busy, ids_only, other_host])
def test_without_a_backup_the_build_stops(orch, monkeypatch, bad):
    answer(monkeypatch, bad())
    assert orch.get_job(build(orch))["state"] == "FAILED"


@pytest.mark.parametrize("bad", [busy, ids_only, other_host])
def test_the_backup_is_used_and_labelled(make_orchestrator, vendor_factory, monkeypatch, bad):
    orch = make_orchestrator(vendor_factory, backup_profiles=BACKUP_PROFILES)
    answer(monkeypatch, bad())
    job = build(orch)
    assert orch.get_job(job)["state"] == "AWAITING_PLAN_APPROVAL"
    assert "checked by hand" in orch.plan(job)["notice"]
    detail = orch.detail(job)
    assert detail["source"] == "engineer-corrected"
    assert detail["config"]["base_url"] == HOST
    assert orch.valid_approvals(job) == set()


def test_a_busy_model_gets_another_try_before_the_backup(
    make_orchestrator, vendor_factory, monkeypatch
):
    orch = make_orchestrator(vendor_factory, backup_profiles=BACKUP_PROFILES, model_retries=1)
    calls = answer(monkeypatch, busy(), calendly_profile())
    job = build(orch)
    assert len(calls) == 2
    assert orch.plan(job)["notice"] is None  # the model's own plan
