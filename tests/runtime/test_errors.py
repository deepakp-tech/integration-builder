"""Criteria 5-7: error ladder, unparseable/invalid data, 403 fallback (addition B), empty 200."""

import random

import httpx
import pytest

from ce_runtime.errors import (
    AuthError,
    Breaker,
    BreakerOpenError,
    ForbiddenError,
    HttpError,
    RateState,
    UnparseableResponseError,
    UpstreamError,
    with_ladder,
)
from ce_runtime.mappings import map_records
from ce_runtime.steps import run
from schema import Coverage, EntityResult

from .conftest import (
    WINDOW,
    FakeClock,
    forbidden,
    is_org_events,
    is_path,
    is_self_events,
    json_page,
    load,
    profile,
)

OK = {"collection": [], "pagination": {"next_page": None}}


class Sender:
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def __call__(self):
        self.calls += 1
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def ladder(send, clock=None, rate=None, breaker=None, seed=7, **kw):
    clock = clock or FakeClock()
    return with_ladder(
        send,
        rate=rate or RateState("X-RateLimit-Limit", "X-RateLimit-Reset", 0.2),
        breaker=breaker or Breaker(),
        required_scopes=["users:read"],
        clock=clock,
        sleep=clock.sleep,
        rng=random.Random(seed),
        **kw,
    )


def r(status, body=OK, headers=None, content=None):
    if content is not None:
        return httpx.Response(status, content=content, headers=headers)
    return httpx.Response(status, json=body, headers=headers)


# --- criterion 5 ---------------------------------------------------------------


def test_401_not_retried():
    send = Sender(r(401), r(200))
    with pytest.raises(AuthError):
        ladder(send)
    assert send.calls == 1


def test_403_not_retried_and_carries_required_scopes():
    send = Sender(r(403), r(200))
    with pytest.raises(ForbiddenError) as e:
        ladder(send)
    assert send.calls == 1
    assert e.value.required_scopes == ["users:read"]


def test_429_waits_for_reset_header():
    clock = FakeClock()
    send = Sender(r(429, headers={"X-RateLimit-Reset": "7"}), r(200))
    result = ladder(send, clock=clock)
    assert clock.sleeps == [7]
    assert result.retries == 1 and send.calls == 2


def test_429_without_reset_header_backs_off():
    clock = FakeClock()
    ladder(Sender(r(429), r(200)), clock=clock)
    assert len(clock.sleeps) == 1 and clock.sleeps[0] > 0


@pytest.mark.parametrize("limit,budget", [(10, 2), (500, 100)])
def test_budget_is_20_percent_of_header_limit(limit, budget):
    clock = FakeClock()
    rate = RateState("X-RateLimit-Limit", "X-RateLimit-Reset", 0.2)
    headers = {"X-RateLimit-Limit": str(limit), "X-RateLimit-Reset": "30"}
    for _ in range(budget):
        ladder(Sender(r(200, headers=headers)), clock=clock, rate=rate)
    assert clock.sleeps == []
    ladder(Sender(r(200, headers=headers)), clock=clock, rate=rate)
    assert clock.sleeps == [30]


def test_5xx_backoff_with_seeded_jitter_then_breaker():
    clock = FakeClock()
    breaker = Breaker()
    send = Sender(*[r(500)] * 5)
    with pytest.raises(UpstreamError):
        ladder(send, clock=clock, breaker=breaker)
    assert send.calls == 5  # 1 + 4 retries
    rng = random.Random(7)
    expected = [2**i + rng.uniform(0, 1) for i in range(4)]
    assert clock.sleeps == pytest.approx(expected)
    again = Sender(r(200))
    with pytest.raises(BreakerOpenError):
        ladder(again, clock=clock, breaker=breaker)
    assert again.calls == 0


def test_5xx_then_success():
    result = ladder(Sender(r(500), r(503), r(200)))
    assert result.retries == 2


def test_timeout_retried():
    req = httpx.Request("GET", "http://proxy.test/x")
    result = ladder(Sender(httpx.ReadTimeout("t", request=req), r(200)))
    assert result.retries == 1


def test_other_4xx_not_retried():
    send = Sender(r(404), r(200))
    with pytest.raises(HttpError):
        ladder(send)
    assert send.calls == 1


# --- criterion 6 ---------------------------------------------------------------


def test_unparseable_retried_at_most_twice_then_ok():
    result = ladder(Sender(r(200, content=b"<html>"), r(200, content=b"{"), r(200)))
    assert result.retries == 2 and result.body == OK


def test_unparseable_fails_after_two_retries():
    send = Sender(*[r(200, content=b"nope")] * 4)
    with pytest.raises(UnparseableResponseError):
        ladder(send)
    assert send.calls == 3


def _map(prof, result):
    return map_records(prof, result, tenant_id="t1", app_id="calendly", connector_version="v1")


def test_schema_invalid_record_quarantined_rest_kept(vendor, client, run_kwargs):
    p2 = load("memberships_p2")
    p2["collection"][0]["created_at"] = "yesterday"
    vendor.on(is_path("/organization_memberships", "MEM2"), httpx.Response(200, json=p2))
    prof = profile()
    mapped = _map(prof, run(prof, client, **run_kwargs))
    assert mapped.quarantined == {"User": 1, "UsageMetric": 0}
    assert not mapped.run_quarantined
    members = [u for u in mapped.users if u.provenance.endpoint == "/organization_memberships"]
    assert len(members) == 2


def test_missing_required_field_quarantines_run(vendor, client, run_kwargs):
    p2 = load("memberships_p2")
    del p2["collection"][0]["user"]["uri"]
    vendor.on(is_path("/organization_memberships", "MEM2"), httpx.Response(200, json=p2))
    prof = profile()
    mapped = _map(prof, run(prof, client, **run_kwargs))
    assert mapped.run_quarantined
    assert "source_user_id" in mapped.quarantine_reason


# --- criterion 7 and addition B: fallback-only steps -----------------------------


def test_fallback_step_skipped_in_normal_run(vendor, client, run_kwargs):
    result = run(profile(), client, **run_kwargs)
    assert not any(is_self_events(q) for q in vendor.requests)
    assert result.coverage is Coverage.full
    assert "events_self" not in result.entity_results
    assert result.fallbacks == {}


def test_403_on_org_events_runs_fallback_partial(vendor, client, run_kwargs):
    vendor.on(is_org_events, forbidden())
    result = run(profile(), client, **run_kwargs)
    self_reqs = [q for q in vendor.requests if is_self_events(q)]
    assert len(self_reqs) == 1
    assert self_reqs[0].url.params["user"] == load("users_me")["resource"]["uri"]
    assert self_reqs[0].url.params["min_start_time"] == WINDOW[0]
    assert self_reqs[0].url.params["max_start_time"] == WINDOW[1]
    assert result.coverage is Coverage.partial
    assert result.entity_results["scheduled_events"] is EntityResult.forbidden
    assert result.entity_results["events_self"] is EntityResult.verified
    assert result.fallbacks == {"scheduled_events": "events_self"}


def test_fallback_records_are_mapped_with_owner_mappings(vendor, client, run_kwargs):
    vendor.on(is_org_events, forbidden())
    prof = profile()
    mapped = _map(prof, run(prof, client, **run_kwargs))
    assert [(m.user_ref, m.value) for m in mapped.usage] == [
        ("00000000-0000-4000-8000-0000000000b1", 2)
    ]


def test_fallback_target_forbidden_too(vendor, client, run_kwargs):
    vendor.on(is_org_events, forbidden())
    vendor.on(is_self_events, forbidden())
    result = run(profile(), client, **run_kwargs)
    assert result.entity_results["events_self"] is EntityResult.forbidden
    assert result.coverage is Coverage.partial


def test_mark_forbidden_continues_with_partial_coverage(vendor, client, run_kwargs):
    vendor.on(is_path("/organization_memberships"), forbidden())
    result = run(profile(), client, **run_kwargs)
    assert result.entity_results["members"] is EntityResult.forbidden
    assert result.coverage is Coverage.partial
    assert "members" not in result.records


def test_on_403_fail_stops_run_with_scopes(vendor, client, run_kwargs):
    vendor.on(lambda q: q.url.path == "/users/me", forbidden())
    with pytest.raises(ForbiddenError) as e:
        run(profile(), client, **run_kwargs)
    assert e.value.required_scopes == []


def test_empty_200_is_unverified_not_zero(vendor, client, run_kwargs):
    vendor.on(lambda q: q.url.path.endswith("/invitations"), json_page([]))
    result = run(profile(), client, **run_kwargs)
    assert result.entity_results["invitations"] is EntityResult.unverified
    assert result.entity_results["members"] is EntityResult.verified


@pytest.mark.parametrize("header", ["Retry-After", "X-RateLimit-Reset", "RateLimit-Reset"])
def test_a_plan_without_a_reset_header_still_waits_as_long_as_asked(header):
    clock = FakeClock()
    rate = RateState(None, None, 0.2)
    ladder(Sender(r(429, headers={header: "60"}), r(200)), clock=clock, rate=rate)
    assert clock.sleeps == [60]


def test_an_unreadable_retry_after_falls_through_to_the_next_header():
    clock = FakeClock()
    headers = {"Retry-After": "Fri, 25 Dec 2026 12:00:00 GMT", "X-RateLimit-Reset": "60"}
    rate = RateState(None, None, 0.2)
    ladder(Sender(r(429, headers=headers), r(200)), clock=clock, rate=rate)
    assert clock.sleeps == [60]


def test_a_header_named_in_the_plan_wins():
    clock = FakeClock()
    rate = RateState(None, "X-RateLimit-Reset", 0.2)
    headers = {"Retry-After": "5", "X-RateLimit-Reset": "60"}
    ladder(Sender(r(429, headers=headers), r(200)), clock=clock, rate=rate)
    assert clock.sleeps == [60]
