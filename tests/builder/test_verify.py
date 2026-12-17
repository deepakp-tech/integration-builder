"""T05 criteria 3 and 4: deterministic spec checks."""

import copy

import jsonschema
import pytest

from builder.verify import verify


def _failed(result):
    return [c for c in result.checks if not c.ok]


def _step(p, step_id):
    return next(s for s in p["steps"] if s["id"] == step_id)


def test_expected_profile_verifies(expected_profile, calendly_index):
    result = verify(expected_profile, calendly_index)
    assert not _failed(result), _failed(result)
    assert result.verified
    assert {c.kind for c in result.checks} == {"path", "parameter", "jsonpath"}


def test_spec_parameter_names_recorded(expected_profile, calendly_index):
    result = verify(expected_profile, calendly_index)
    check = next(c for c in result.checks if c.kind == "path" and c.step_id == "invitations")
    assert check.spec_path == "/organizations/{uuid}/invitations"
    assert check.target == "GET /organizations/{org_uuid}/invitations"


def test_checks_are_stored_beside_the_profile_not_in_it(expected_profile, calendly_index):
    before = copy.deepcopy(expected_profile)
    stored = verify(expected_profile, calendly_index).to_dict()
    assert expected_profile == before and "checks" not in expected_profile
    assert stored["verified"] is True and stored["checks"][0]["ok"] is True


def _set(step_id, key, value):
    return lambda p: _step(p, step_id).__setitem__(key, value)


@pytest.mark.parametrize(
    "mutate,kind,needle",
    [
        (_set("members", "path", "/organization_people"), "path", "/organization_people"),
        (_set("invitations", "path", "/organizations/invitations"), "path", "invitations"),
        (_set("invitations", "path", "/{org_uuid}/organizations/invitations"), "path", "inv"),
        (lambda p: _step(p, "members")["params"].__setitem__("team", "x"), "parameter", "team"),
        (lambda p: _step(p, "invitations").__setitem__("path_bindings", {}), "parameter", "org_uu"),
        (lambda p: p["pagination"].__setitem__("page_size_param", "limit"), "parameter", "limit"),
        (_set("members", "extract", "$.items[*]"), "jsonpath", "$.items[*]"),
        (lambda p: p["pagination"].__setitem__("next", "$.paging.next"), "jsonpath", "paging"),
        (lambda p: p["mappings"]["User"][1].__setitem__("source", "$.user.mail"), "jsonpath",
         "$.user.mail"),
        (lambda p: _step(p, "members")["params"].__setitem__("organization", "{me.org_id}"),
         "jsonpath", "org_id"),
    ],
)  # fmt: skip
def test_inventions_are_flagged(mutate, kind, needle, expected_profile, calendly_index):
    mutate(expected_profile)
    result = verify(expected_profile, calendly_index)
    assert not result.verified
    bad = _failed(result)
    assert any(c.kind == kind and needle in c.target for c in bad), bad


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p.__setitem__("confidence", 0.9),
        lambda p: p["steps"][0].__setitem__("confidence", 1),
        lambda p: p["mappings"]["User"][0].__setitem__("score", 1),
    ],
)
def test_confidence_fields_rejected(mutate, expected_profile, calendly_index):
    mutate(expected_profile)
    with pytest.raises(jsonschema.ValidationError):
        verify(expected_profile, calendly_index)


def test_unsupported_pattern_is_not_verified(calendly_index):
    result = verify({"result": "unsupported_pattern", "reason": "offset paging"}, calendly_index)
    assert not result.verified and result.checks == []
