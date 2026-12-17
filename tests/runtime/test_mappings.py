"""Calendly config -> expected User and UsageMetric records."""

from datetime import UTC, datetime, timedelta

from ce_runtime.mappings import map_records
from ce_runtime.steps import run
from schema import Role, UserStatus

from .conftest import profile


def _mapped(client, run_kwargs):
    prof = profile()
    return map_records(
        prof,
        run(prof, client, **run_kwargs),
        tenant_id="t1",
        app_id="calendly",
        connector_version="v1",
    )


def _id(n):
    return f"00000000-0000-4000-8000-0000000000{n}"


def test_members_mapped(client, run_kwargs):
    m = _mapped(client, run_kwargs)
    members = [u for u in m.users if u.provenance.endpoint == "/organization_memberships"]
    got = [(u.source_user_id, u.email, u.role, u.role_raw, u.status) for u in members]
    assert got == [
        (_id("b1"), "ada@example.com", Role.admin, "owner", UserStatus.active),
        (_id("b2"), "bob@example.com", Role.member, "user", UserStatus.active),
        (_id("b3"), "cara@example.com", Role.admin, "admin", UserStatus.active),
    ]
    assert members[0].display_name == "Ada Admin"
    assert members[0].created_at == datetime(2026, 1, 5, 10, 0, tzinfo=UTC)
    assert members[0].last_active_at is None
    assert members[0].tenant_id == "t1" and members[0].app_id == "calendly"
    assert members[0].provenance.connector_version == "v1"
    assert members[0].raw["role"] == "owner"


def test_invitations_mapped_separately(client, run_kwargs):
    m = _mapped(client, run_kwargs)
    inv = [u for u in m.users if u.provenance.endpoint.endswith("/invitations")]
    assert [(u.email, u.status, u.role) for u in inv] == [
        ("dan@example.com", UserStatus.invited, Role.unknown),
        ("bob@example.com", UserStatus.invited, Role.unknown),
    ]
    assert inv[0].source_user_id == "00000000-0000-4000-8000-0000000002c1"


def test_usage_is_daily_hosted_events_proxy(client, run_kwargs):
    m = _mapped(client, run_kwargs)
    got = [(u.user_ref, u.period_start, u.value) for u in m.usage]
    assert got == [
        (_id("b1"), datetime(2026, 12, 10, tzinfo=UTC), 2),
        (_id("b2"), datetime(2026, 12, 11, tzinfo=UTC), 1),
    ]
    for u in m.usage:
        assert u.metric == "scheduled_events_hosted"
        assert u.is_proxy is True
        assert u.period_end - u.period_start == timedelta(days=1)


def test_nothing_quarantined_on_clean_data(client, run_kwargs):
    m = _mapped(client, run_kwargs)
    assert m.quarantined == {"User": 0, "UsageMetric": 0}
    assert not m.run_quarantined
