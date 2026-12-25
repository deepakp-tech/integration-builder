"""A plan may map both a source and the fallback that stands in for it. Exactly one is read, so
activity must be neither lost when the main source works nor doubled when it is refused."""

import copy
from datetime import UTC, datetime

import httpx
import pytest

from app.orchestrator import _usage_summary
from ce_runtime.client import Client
from harness.assertions import run_job
from tests.app.conftest import calendly_profile, own_membership
from tests.runtime.conftest import VENDOR, WINDOW, Vendor, forbidden, is_org_events


def both_mapped() -> dict:
    profile = copy.deepcopy(calendly_profile())
    rows = profile["mappings"]["UsageMetric"]
    rows += [{**r, "step": "events_self"} for r in list(rows)]
    return profile


def usage(profile: dict, refused: bool) -> dict:
    vendor = Vendor()
    vendor.on(lambda r: "user" in r.url.params and "member" in r.url.path, own_membership(None))
    if refused:
        vendor.on(is_org_events, forbidden())
    client = Client(VENDOR, transport=httpx.MockTransport(vendor.handler))
    now = datetime(2026, 12, 17, tzinfo=UTC).timestamp()
    out = run_job(profile, client, window=WINDOW, clock=lambda: now, sleep=lambda _: None)
    assert out.mapped is not None
    return _usage_summary(profile, out)


@pytest.mark.parametrize("refused", [False, True])
def test_mapping_the_fallback_too_changes_nothing(refused):
    expected = usage(calendly_profile(), refused)
    assert expected["total"]
    assert usage(both_mapped(), refused) == expected
