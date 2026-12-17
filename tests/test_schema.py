from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from schema import (
    AppCapabilities,
    Coverage,
    EntityResult,
    Provenance,
    Role,
    RunMetadata,
    TokenRole,
    UsageMetric,
    User,
    UserStatus,
    stable_id,
)

FETCHED = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def _prov(**kw):
    return Provenance(
        endpoint="/organization_memberships", fetched_at=FETCHED, connector_version="v1", **kw
    )


def _user(**kw):
    base = dict(
        tenant_id="t1",
        app_id="calendly",
        source_user_id="https://api.calendly.com/users/ABC123",
        email="Ada.Lovelace@Example.COM",
        display_name="Ada",
        status=UserStatus.active,
        role_raw="owner",
        role=Role.admin,
        created_at=datetime(2026, 1, 1, 9, 0, tzinfo=timezone(timedelta(hours=2))),
        raw={"uri": "x"},
        provenance=_prov(),
    )
    base.update(kw)
    return User(**base)


def test_aware_timestamp_converted_to_utc():
    u = _user()
    assert u.created_at.utcoffset() == timedelta(0)
    assert u.created_at == datetime(2026, 1, 1, 7, 0, tzinfo=UTC)


@pytest.mark.parametrize("field", ["created_at", "last_active_at"])
def test_naive_timestamp_rejected(field):
    with pytest.raises(ValidationError):
        _user(**{field: datetime(2026, 1, 1, 9, 0)})


def test_naive_provenance_timestamp_rejected():
    with pytest.raises(ValidationError):
        Provenance(endpoint="/x", fetched_at=datetime(2026, 1, 1), connector_version="v1")


def test_iso_string_with_offset_parsed_to_utc():
    u = _user(created_at="2026-01-01T09:00:00+02:00")
    assert u.created_at == datetime(2026, 1, 1, 7, 0, tzinfo=UTC)


def test_iso_string_without_offset_rejected():
    with pytest.raises(ValidationError):
        _user(created_at="2026-01-01T09:00:00")


def test_email_lowercased():
    assert _user().email == "ada.lovelace@example.com"


def test_uri_id_becomes_stable_id():
    assert _user().source_user_id == "ABC123"


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("https://api.calendly.com/users/ABC123", "ABC123"),
        ("https://api.calendly.com/users/ABC123/", "ABC123"),
        ("ABC123", "ABC123"),
        ("urn:example:user:42", "42"),
    ],
)
def test_stable_id(raw, expected):
    assert stable_id(raw) == expected


def test_stable_id_is_deterministic():
    assert stable_id("https://a.b/users/X") == stable_id("https://a.b/users/X")


def test_unknown_last_active_stays_none_not_defaulted():
    u = _user()
    assert u.last_active_at is None


def test_unknown_enums_exist_and_are_not_defaults():
    assert UserStatus.unknown.value == "unknown"
    assert Role.unknown.value == "unknown"
    with pytest.raises(ValidationError):
        _user(status=None)


def test_usage_metric_timestamps_utc():
    m = UsageMetric(
        user_ref="ABC123",
        metric="scheduled_events_hosted",
        value=3,
        period_start="2026-12-01T00:00:00Z",
        period_end="2026-12-02T00:00:00Z",
        is_proxy=True,
    )
    assert m.period_start.tzinfo is not None
    with pytest.raises(ValidationError):
        UsageMetric(
            user_ref="A",
            metric="m",
            value=1,
            period_start=datetime(2026, 12, 1),
            period_end=datetime(2026, 12, 2, tzinfo=UTC),
            is_proxy=True,
        )


def test_app_capabilities():
    c = AppCapabilities(
        app_id="calendly", has_last_active=False, usage_is_proxy=True, coverage=Coverage.partial
    )
    assert c.coverage is Coverage.partial


def _run(**kw):
    base = dict(
        app_id="calendly",
        connector_version="v1",
        token_role=TokenRole.admin,
        coverage=Coverage.full,
        entity_results={"members": EntityResult.verified, "invitations": EntityResult.forbidden},
    )
    base.update(kw)
    return RunMetadata(**base)


def test_run_metadata_valid():
    r = _run()
    assert r.entity_results["invitations"] is EntityResult.forbidden


@pytest.mark.parametrize("missing", ["token_role", "coverage", "entity_results"])
def test_run_metadata_requires_fields(missing):
    kw = dict(
        app_id="calendly",
        connector_version="v1",
        token_role="admin",
        coverage="full",
        entity_results={"members": "verified"},
    )
    del kw[missing]
    with pytest.raises(ValidationError):
        RunMetadata(**kw)


def test_entity_results_distinguish_empty_forbidden_failed():
    values = {e.value for e in EntityResult}
    assert values == {"verified", "unverified", "forbidden", "failed"}


def test_run_metadata_rejects_unknown_entity_result():
    with pytest.raises(ValidationError):
        _run(entity_results={"members": "ok"})
