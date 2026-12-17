import copy
import json
from pathlib import Path

import jsonschema
import pytest

from builder.profile import validate_profile

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "builder" / "profile_schema.json").read_text())
CALENDLY = json.loads((ROOT / "tests" / "fixtures" / "calendly_profile.json").read_text())


def validate(doc):
    validate_profile(doc)


def test_schema_is_valid_draft_2020_12():
    jsonschema.Draft202012Validator.check_schema(SCHEMA)


def test_calendly_profile_validates():
    validate(CALENDLY)


def test_unsupported_pattern_needs_only_result_and_reason():
    validate({"result": "unsupported_pattern", "reason": "GraphQL only"})


def test_supported_requires_core_sections():
    with pytest.raises(jsonschema.ValidationError):
        validate({"result": "supported"})


def _mutate(fn):
    doc = copy.deepcopy(CALENDLY)
    fn(doc)
    return doc


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "get"])
def test_non_get_method_rejected(method):
    doc = _mutate(lambda d: d["steps"][0].__setitem__("method", method))
    with pytest.raises(jsonschema.ValidationError):
        validate(doc)


@pytest.mark.parametrize(
    "where",
    [
        lambda d: d.__setitem__("confidence", 0.9),
        lambda d: d["steps"][1].__setitem__("confidence", 0.9),
        lambda d: d["mappings"]["User"][0].__setitem__("score", 0.8),
        lambda d: d["capabilities"].__setitem__("confidence", "high"),
        lambda d: d["pagination"].__setitem__("score", 1),
        lambda d: d["steps"][1]["params"].__setitem__("confidence", "1"),
        lambda d: d["mappings"]["User"][4]["transform"].__setitem__("confidence", 1),
    ],
)
def test_confidence_or_score_rejected(where):
    with pytest.raises(jsonschema.ValidationError):
        validate(_mutate(where))


def test_checks_cannot_come_from_model():
    with pytest.raises(jsonschema.ValidationError):
        validate(_mutate(lambda d: d.__setitem__("checks", {"passed": True})))


def test_unknown_transform_rejected():
    doc = _mutate(lambda d: d["mappings"]["User"][0].__setitem__("transform", "eval"))
    with pytest.raises(jsonschema.ValidationError):
        validate(doc)


def test_const_mapping_requires_reason():
    doc = _mutate(lambda d: d["mappings"]["User"][5].pop("reason"))
    with pytest.raises(jsonschema.ValidationError):
        validate(doc)


def test_non_const_mapping_requires_source():
    doc = _mutate(lambda d: d["mappings"]["User"][0].pop("source"))
    with pytest.raises(jsonschema.ValidationError):
        validate(doc)


def test_unknown_pagination_strategy_rejected():
    doc = _mutate(lambda d: d["pagination"].__setitem__("strategy", "offset"))
    with pytest.raises(jsonschema.ValidationError):
        validate(doc)


def test_mapping_target_must_be_a_schema_field():
    doc = _mutate(lambda d: d["mappings"]["User"][0].__setitem__("target", "ssn"))
    with pytest.raises(jsonschema.ValidationError):
        validate(doc)


def test_budget_fraction_bounded():
    doc = _mutate(lambda d: d["rate_limit"].__setitem__("budget_fraction", 1.5))
    with pytest.raises(jsonschema.ValidationError):
        validate(doc)


def _step(doc, step_id):
    return next(s for s in doc["steps"] if s["id"] == step_id)


def test_fixture_events_fall_back_to_events_self():
    on_403 = _step(CALENDLY, "scheduled_events")["on_403"]
    assert on_403 == {"fallback": "events_self", "coverage": "partial"}
    assert _step(CALENDLY, "events_self")["params"]["user"] == "{me.uri}"


def test_valid_fallback_passes():
    validate(CALENDLY)


def test_fallback_to_unknown_step_fails():
    doc = _mutate(lambda d: _step(d, "scheduled_events")["on_403"].__setitem__("fallback", "nope"))
    with pytest.raises(jsonschema.ValidationError, match="not a step id"):
        validate(doc)


def test_fallback_to_itself_fails():
    doc = _mutate(
        lambda d: _step(d, "scheduled_events")["on_403"].__setitem__("fallback", "scheduled_events")
    )
    with pytest.raises(jsonschema.ValidationError):
        validate(doc)


@pytest.mark.parametrize(
    "on_403",
    [
        {"fallback": "events_self", "coverage": "full"},
        {"fallback": "events_self"},
        {"fallback": "events_self", "coverage": "partial", "confidence": 1},
        "ignore",
    ],
)
def test_malformed_on_403_fails(on_403):
    doc = _mutate(lambda d: _step(d, "scheduled_events").__setitem__("on_403", on_403))
    with pytest.raises(jsonschema.ValidationError):
        validate(doc)


def test_duplicate_step_ids_fail():
    doc = _mutate(lambda d: d["steps"].append(copy.deepcopy(d["steps"][0])))
    with pytest.raises(jsonschema.ValidationError, match="duplicate"):
        validate(doc)


def test_mapping_to_unknown_step_fails():
    doc = _mutate(lambda d: d["mappings"]["User"][0].__setitem__("step", "ghost"))
    with pytest.raises(jsonschema.ValidationError):
        validate(doc)
