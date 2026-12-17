"""Fault suite on replayed recordings: faults are injected on top of the egress guard."""

from ce_runtime.client import Client
from ce_runtime.errors import AuthError, RepeatedCursorError, UpstreamError
from harness.assertions import run_job
from harness.faults import Fault, FaultTransport
from tests.harness.conftest import calendly_profile
from tests.runtime.conftest import VENDOR

MEMBERS = "/organization_memberships"


def faulty(recordings, *faults: Fault) -> Client:
    egress = Client.for_vendor(VENDOR, mode="replay", recordings_dir=recordings).egress
    return Client(VENDOR, transport=FaultTransport(egress, list(faults)))


def test_500_on_page_2_fails_without_publishing(recordings, run_kwargs, clock):
    client = faulty(recordings, Fault(MEMBERS, page=2, status=500))
    out = run_job(calendly_profile(), client, **run_kwargs)
    assert out.state == "FAILED_RESUMABLE"
    assert not out.published
    assert out.mapped is None
    assert isinstance(out.error, UpstreamError)
    assert out.entity_results["members"] == "failed"
    assert out.error.checkpoint.step_id == "members"
    assert out.error.checkpoint.cursor is not None  # resumable from page 2
    assert clock.sleeps  # backed off before giving up


def test_403_names_the_permission_and_never_reports_zero_users(recordings, run_kwargs):
    client = faulty(recordings, Fault(MEMBERS, page=1, status=403, times=None))
    out = run_job(calendly_profile(), client, **run_kwargs)
    assert out.entity_results["members"] == "forbidden"
    assert out.coverage == "partial"
    assert out.users_total is None
    assert "members" in out.message
    assert "0 users" not in out.message


def test_403_message_names_required_scopes(recordings, run_kwargs):
    p = calendly_profile()
    p["auth"]["required_scopes"] = ["users:read"]
    client = faulty(recordings, Fault(MEMBERS, page=1, status=403, times=None))
    out = run_job(p, client, **run_kwargs)
    assert "users:read" in out.message


def test_401_pauses(recordings, run_kwargs):
    client = faulty(recordings, Fault("/users/me", page=1, status=401, times=None))
    out = run_job(calendly_profile(), client, **run_kwargs)
    assert out.state == "PAUSED_AUTH"
    assert not out.published
    assert isinstance(out.error, AuthError)
    assert out.error.checkpoint is not None


def test_429_waits_for_the_reset_header(recordings, run_kwargs, clock):
    fault = Fault(MEMBERS, page=2, status=429, headers={"X-RateLimit-Reset": "37"}, times=1)
    client = faulty(recordings, fault)
    out = run_job(calendly_profile(), client, **run_kwargs)
    assert 37 in clock.sleeps
    assert out.state == "PUBLISHED" and out.published
    assert out.entity_results["members"] == "verified"
    assert all(c.ok for c in out.checks), [c for c in out.checks if not c.ok]


def test_repeated_cursor_stops_the_run(recordings, run_kwargs):
    client = faulty(recordings, Fault(MEMBERS, page=2, repeat_cursor=True))
    out = run_job(calendly_profile(), client, **run_kwargs)
    assert isinstance(out.error, RepeatedCursorError)
    assert out.state == "FAILED_RESUMABLE"
    assert not out.published


def test_faults_count_pages_by_distinct_url_not_by_retry(recordings, run_kwargs, clock):
    """Two 500s on page 2 then recovery: the retries hit the same page, and the run succeeds."""
    client = faulty(recordings, Fault(MEMBERS, page=2, status=500, times=2))
    out = run_job(calendly_profile(), client, **run_kwargs)
    assert out.published
    assert len(clock.sleeps) == 2


def test_faulted_responses_are_what_the_checks_see(recordings, run_kwargs):
    client = faulty(recordings, Fault(MEMBERS, page=1, status=403, times=None))
    run_job(calendly_profile(), client, **run_kwargs)
    statuses = [e.status for e in client.transport.exchanges if e.path == MEMBERS]
    assert statuses == [403]
