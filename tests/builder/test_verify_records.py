"""Mapping sources must be guaranteed by the step's response schema, and every value the spec
lists for a mapped field must have a mapping."""

from builder.verify import verify


def _failed(result):
    return [c for c in result.checks if not c.ok]


def _row(p, step, target):
    return next(r for r in p["mappings"]["User"] if r["step"] == step and r["target"] == target)


def test_the_live_failure_invitation_id_from_a_field_pending_records_lack(
    expected_profile, calendly_index
):
    _row(expected_profile, "invitations", "source_user_id")["source"] = "$.user"
    result = verify(expected_profile, calendly_index)
    assert not result.verified
    [bad] = _failed(result)
    assert (bad.step_id, bad.target, bad.model, bad.field) == (
        "invitations",
        "$.user",
        "User",
        "source_user_id",
    )
    assert "every record" in bad.detail


def test_an_optional_field_may_feed_an_optional_target(expected_profile, calendly_index):
    expected_profile["mappings"]["User"].append(
        {"step": "invitations", "target": "display_name", "source": "$.user",
         "transform": "identity", "reason": "Optional."}
    )  # fmt: skip
    assert verify(expected_profile, calendly_index).verified


def test_an_unmapped_role_value_is_flagged(expected_profile, calendly_index):
    del _row(expected_profile, "members", "role")["transform"]["map"]["admin"]
    result = verify(expected_profile, calendly_index)
    assert not result.verified
    [bad] = _failed(result)
    assert (bad.kind, bad.step_id, bad.field) == ("enum", "members", "role")
    assert "admin" in bad.detail


def test_a_request_filter_limits_the_values_that_need_a_mapping(expected_profile, calendly_index):
    assert verify(expected_profile, calendly_index).verified  # status=pending: only pending
    step = next(s for s in expected_profile["steps"] if s["id"] == "invitations")
    step["params"] = {}
    [bad] = _failed(verify(expected_profile, calendly_index))
    assert bad.field == "status" and "accepted" in bad.detail and "declined" in bad.detail
