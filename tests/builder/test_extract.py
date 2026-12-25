"""T05 criteria 1 and 2, and extract plumbing. Accuracy (5) is a live eval: test_extract_live."""

import copy
import json
import logging
import re

import pytest

from builder import extract as ex
from builder.profile import SCHEMA_PATH, validate_profile
from model.adapter import Usage
from model.providers.fake import FakeProvider, prompt_hash

from .conftest import RECORDINGS
from .scoring import score

SCHEMA = json.loads(SCHEMA_PATH.read_text())


@pytest.fixture
def fake_env(monkeypatch):
    def use(directory):
        monkeypatch.setenv("MODEL_PROVIDER", "fake")
        monkeypatch.setenv("MODEL_NAME", "fake")
        monkeypatch.setenv("FAKE_RECORDINGS_DIR", str(directory))
        monkeypatch.delenv("FALLBACK_PROVIDER", raising=False)

    return use


def _examples(prompt):
    return [json.loads(b) for b in re.findall(r"```json profile\n(.*?)```", prompt, re.S)]


def test_prompt_holds_schema_shapes_and_two_valid_examples(calendly_shapes):
    prompt = ex.build_prompt(calendly_shapes)
    assert json.dumps(SCHEMA, separators=(",", ":")) in prompt
    assert json.dumps(calendly_shapes, separators=(",", ":")) in prompt
    examples = _examples(prompt)
    assert len(examples) == 2
    for example in examples:
        validate_profile(example)


def test_prompt_has_no_spec_prose_and_examples_are_not_calendly(calendly_shapes, calendly_index):
    prompt = ex.build_prompt(calendly_shapes)
    description = calendly_index.operations[("GET", "/scheduled_events")].definition["description"]
    assert description[:60] not in prompt
    template = ex.TEMPLATE.read_text().lower()
    for word in ("calendly", "organization_memberships", "scheduled_events", "invitations"):
        assert word not in template


def test_prompt_token_estimate_logged_and_under_limit(
    calendly_shapes, fake_env, tmp_path, caplog, expected_profile
):
    fake_env(tmp_path)
    prompt = ex.build_prompt(calendly_shapes)
    FakeProvider(tmp_path).save(prompt, SCHEMA, expected_profile, 1234, 56)
    with caplog.at_level(logging.INFO, logger="builder.extract"):
        result = ex.extract(calendly_shapes)
    logged = [json.loads(r.getMessage()) for r in caplog.records if r.name == "builder.extract"]
    assert logged[0]["estimated_tokens"] == ex.estimate_tokens(prompt) <= ex.MAX_PROMPT_TOKENS
    assert logged[-1]["input_tokens"] == 1234
    assert result.profile == expected_profile
    assert result.usage.input_tokens == 1234


def test_oversized_prompt_is_never_sent(fake_env, tmp_path):
    fake_env(tmp_path)
    huge = {"operations": ["x" * 200_000]}
    with pytest.raises(ex.ExtractionError, match="40000"):
        ex.extract(huge)


@pytest.mark.parametrize(
    "mutate,message",
    [
        (lambda p: p.pop("steps"), "steps"),
        (lambda p: p.__setitem__("confidence", 0.9), "confidence"),
        (lambda p: p.__setitem__("checks", []), "checks"),
        (lambda p: p["mappings"]["User"][0].__setitem__("step", "ghost"), "ghost"),
    ],
)
def test_invalid_output_fails_with_the_error(
    mutate, message, calendly_shapes, fake_env, tmp_path, expected_profile
):
    fake_env(tmp_path)
    bad = copy.deepcopy(expected_profile)
    mutate(bad)
    FakeProvider(tmp_path).save(ex.build_prompt(calendly_shapes), SCHEMA, bad, 1, 1)
    with pytest.raises(ex.ExtractionError, match=message):
        ex.extract(calendly_shapes)


def test_extract_plumbing_with_synthetic_recording(
    calendly_shapes, calendly_index, fake_env, expected_profile, monkeypatch
):
    """Adapter call, validation, verification, checks stored beside the profile. Not accuracy."""
    fake_env(RECORDINGS)
    prompt = ex.build_prompt(calendly_shapes)
    recording = json.loads((RECORDINGS / f"{prompt_hash(prompt, SCHEMA)}.json").read_text())
    assert recording["synthetic"] is True
    calls = []
    real = ex.complete_structured
    monkeypatch.setattr(ex, "complete_structured", lambda *a: calls.append(a) or real(*a))

    result = ex.extract(calendly_shapes, calendly_index)

    assert calls == [(prompt, SCHEMA)]
    assert result.profile == expected_profile and "checks" not in result.profile
    assert result.verification.verified is True
    assert {c.kind for c in result.verification.checks} == {"path", "parameter", "jsonpath"}
    assert all(c.ok for c in result.verification.checks)


def test_extract_reports_unverified_output(
    calendly_shapes, calendly_index, fake_env, tmp_path, expected_profile
):
    fake_env(tmp_path)
    invented = copy.deepcopy(expected_profile)
    invented["steps"][1]["path"] = "/organization_people"
    FakeProvider(tmp_path).save(ex.build_prompt(calendly_shapes), SCHEMA, invented, 1, 1)
    result = ex.extract(calendly_shapes, calendly_index)
    assert result.verification.verified is False
    assert [c.target for c in result.verification.checks if not c.ok][0].endswith("_people")


def test_rate_limit_fields_are_not_scored(expected_profile):
    other = copy.deepcopy(expected_profile)
    other["rate_limit"]["limit_header"] = None
    assert score(expected_profile, other)[0] == 1.0


def test_scoring_ignores_step_ids_binding_names_and_reasons(expected_profile):
    renamed = json.loads(
        json.dumps(expected_profile).replace('"events_self"', '"mine"').replace("{me.", "{who.")
    )
    renamed["steps"][0]["bind_as"] = "who"
    renamed["steps"][2]["path_bindings"] = {"org_uuid": "who.current_organization"}
    renamed["mappings"]["User"][0]["reason"] = "different words"
    assert score(expected_profile, renamed)[0] == 1.0
    renamed["mappings"]["User"][0]["source"] = "$.nope"
    assert score(expected_profile, renamed)[0] < 1.0


@pytest.mark.parametrize(
    "break_profile",
    [
        lambda p: p["mappings"]["User"][0].pop("source"),
        lambda p: p.pop("capabilities"),
    ],
)
def test_extract_repairs_schema_missing_required_fields(
    break_profile,
    calendly_shapes,
    calendly_index,
    fake_env,
    tmp_path,
    expected_profile,
    monkeypatch,
):
    fake_env(tmp_path)
    broken = copy.deepcopy(expected_profile)
    break_profile(broken)
    calls = []
    real_complete = ex.complete_structured
    monkeypatch.setattr(
        ex, "complete_structured", lambda *a: calls.append(a[0]) or real_complete(*a)
    )
    FakeProvider(tmp_path).save(ex.build_prompt(calendly_shapes), SCHEMA, broken, 10, 5)

    # Save the repaired profile for any repair prompt matching the schema check.
    def fake_repair(shapes, profile, failed, index=None):
        calls.append(("repair", failed))
        return ex.Extraction(
            copy.deepcopy(expected_profile),
            ex.Usage(
                provider="fake",
                model="fake",
                input_tokens=20,
                output_tokens=10,
                cost_usd=0.0,
                latency_ms=1,
            ),
        )

    monkeypatch.setattr(ex, "repair", fake_repair)
    result = ex.extract(calendly_shapes, calendly_index)
    assert result.profile == expected_profile
    assert len(calls) == 2 and calls[1][0] == "repair"


def test_extract_schema_repair_stops_after_max_retries(
    calendly_shapes, calendly_index, fake_env, tmp_path, expected_profile
):
    fake_env(tmp_path)
    broken = copy.deepcopy(expected_profile)
    broken["mappings"]["User"][0].pop("source")
    FakeProvider(tmp_path).save(ex.build_prompt(calendly_shapes), SCHEMA, broken, 10, 5)

    # Record identical broken output for both repair attempts so FakeProvider returns it twice.
    from model.adapter import SchemaInvalidOutput

    try:
        ex.complete_structured(ex.build_prompt(calendly_shapes), SCHEMA)
    except SchemaInvalidOutput as e:
        failed = ex._schema_repair_checks(e)
    FakeProvider(tmp_path).save(
        ex.build_repair_prompt(calendly_shapes, broken, failed), SCHEMA, broken, 10, 5
    )

    pattern = r"after 2 repair attempts.*'source'.*mappings\.User\.0"
    with pytest.raises(ex.ExtractionError, match=pattern):
        ex.extract(calendly_shapes, calendly_index)


def test_a_plan_never_sets_whose_data_this_is(expected_profile, monkeypatch):
    plan = copy.deepcopy(expected_profile)
    for target in ("app_id", "tenant_id"):
        row = {"step": "members", "target": target, "source": "$.organization"}
        plan["mappings"]["User"].insert(0, {**row, "transform": "stable_id", "reason": "x"})
    usage = Usage(
        provider="p", model="m", input_tokens=1, output_tokens=1, cost_usd=0, latency_ms=1
    )
    monkeypatch.setattr(ex, "complete_structured", lambda *a, **k: (plan, usage))
    profile, _ = ex._call("prompt")
    assert profile == expected_profile
