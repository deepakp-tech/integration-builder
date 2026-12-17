"""T05 criteria 1, 2 and 5. The fake provider replays; no network."""

import copy
import json
import logging
import re

import pytest

from builder import extract as ex
from builder.profile import SCHEMA_PATH, validate_profile
from model.providers.fake import FakeProvider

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


def test_recorded_response_matches_expected_profile(calendly_shapes, fake_env, expected_profile):
    fake_env(RECORDINGS)
    result = ex.extract(calendly_shapes)
    share, wrong, extra = score(expected_profile, result.profile)
    assert share >= 0.9, f"{share:.1%}; wrong: {wrong}; extra: {extra}"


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
