"""Criterion 1 (order, bind_as, path bindings) and the time window."""

from datetime import UTC, datetime, timedelta

import httpx

from ce_runtime.steps import fallback_targets, run
from schema import Coverage

from .conftest import ME, ORG, ORG_UUID, WINDOW, is_org_events, profile


def test_steps_run_in_order(vendor, client, run_kwargs):
    run(profile(), client, **run_kwargs)
    assert vendor.paths() == [
        "/users/me",
        "/organization_memberships",
        "/organization_memberships",
        "/organization_memberships",
        f"/organizations/{ORG_UUID}/invitations",
        "/scheduled_events",
        "/scheduled_events",
    ]


def test_bind_as_feeds_params_with_raw_value(vendor, client, run_kwargs):
    run(profile(), client, **run_kwargs)
    first_members = next(r for r in vendor.requests if r.url.path == "/organization_memberships")
    assert first_members.url.params["organization"] == ORG


def test_path_binding_uses_stable_id(vendor, client, run_kwargs):
    run(profile(), client, **run_kwargs)
    assert f"/organizations/{ORG_UUID}/invitations" in vendor.paths()
    assert not any("https" in p for p in vendor.paths())


def test_path_binding_plain_id_unchanged(vendor, client, run_kwargs):
    me = {"uri": ME, "current_organization": ORG_UUID}  # already a plain ID
    vendor.on(lambda r: r.url.path == "/users/me", httpx.Response(200, json={"resource": me}))
    run(profile(), client, **run_kwargs)
    assert f"/organizations/{ORG_UUID}/invitations" in vendor.paths()


def test_window_params_sent_on_org_events(vendor, client, run_kwargs):
    run(profile(), client, **run_kwargs)
    first = next(r for r in vendor.requests if is_org_events(r))
    assert first.url.params["min_start_time"] == WINDOW[0]
    assert first.url.params["max_start_time"] == WINDOW[1]


def test_default_window_is_last_30_days_utc(vendor, client, clock):
    run(profile(), client, clock=clock, sleep=clock.sleep)
    first = next(r for r in vendor.requests if is_org_events(r))
    now = datetime.fromtimestamp(clock.now, UTC)
    end = datetime.fromisoformat(first.url.params["max_start_time"])
    start = datetime.fromisoformat(first.url.params["min_start_time"])
    assert first.url.params["max_start_time"].endswith("Z")
    assert end == now.replace(microsecond=0)
    assert end - start == timedelta(days=30)


def test_fallback_targets_listed():
    assert fallback_targets(profile()) == {"events_self": "scheduled_events"}


def test_normal_run_coverage_full(client, run_kwargs):
    result = run(profile(), client, **run_kwargs)
    assert result.coverage is Coverage.full
