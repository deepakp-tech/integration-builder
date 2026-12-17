"""Criteria 2-4: cursor paging, next_page rewrite (addition A), duplicate and invite flags."""

import httpx
import pytest

from ce_runtime.errors import ForeignHostError, RepeatedCursorError
from ce_runtime.mappings import map_records
from ce_runtime.paginate import rewrite_next
from ce_runtime.steps import run

from .conftest import ORG, PROXY, VENDOR, is_path, json_page, load, profile

REAL_NEXT = (
    "https://api.calendly.com/organization_memberships?count=1"
    "&organization=https%3A%2F%2Fapi.calendly.com%2Forganizations%2F"
    "00000000-0000-4000-8000-00000000000a&page_token=MEM2"
)


def test_follows_next_page_until_token_empty(vendor, client, run_kwargs):
    result = run(profile(), client, **run_kwargs)
    tokens = [
        r.url.params.get("page_token")
        for r in vendor.requests
        if r.url.path == "/organization_memberships"
    ]
    assert tokens == [None, "MEM2", "MEM3"]
    assert len(result.records["members"]) == 3


def test_recording_uses_real_calendly_next_page():
    assert load("memberships_p1")["pagination"]["next_page"] == REAL_NEXT


def test_rewrite_keeps_path_and_query():
    assert rewrite_next(REAL_NEXT, VENDOR, PROXY) == (
        "http://proxy.test/organization_memberships?count=1"
        "&organization=https%3A%2F%2Fapi.calendly.com%2Forganizations%2F"
        "00000000-0000-4000-8000-00000000000a&page_token=MEM2"
    )


def test_rewrite_onto_proxy_base_path():
    out = rewrite_next(REAL_NEXT, VENDOR, "http://proxy.test/v/calendly/")
    assert out.startswith("http://proxy.test/v/calendly/organization_memberships?count=1&")


def test_rewritten_url_is_what_gets_requested(vendor, client, run_kwargs):
    run(profile(), client, **run_kwargs)
    second = [r for r in vendor.requests if r.url.path == "/organization_memberships"][1]
    assert str(second.url) == rewrite_next(REAL_NEXT, VENDOR, PROXY)
    assert all(r.url.host == "proxy.test" for r in vendor.requests)


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example.com/organization_memberships?page_token=X",
        "http://api.calendly.com/organization_memberships?page_token=X",  # downgrade
        "https://api.calendly.com.evil.example.com/x?page_token=X",
        "https://api.calendly.com@evil.example.com/x?page_token=X",
        "https://api.calendly.com:8443/x?page_token=X",
        "//evil.example.com/x?page_token=X",
    ],
)
def test_foreign_host_raises(url):
    with pytest.raises(ForeignHostError):
        rewrite_next(url, VENDOR, PROXY)


def test_foreign_next_page_stops_run_before_request(vendor, client, run_kwargs):
    evil = "https://evil.example.com/organization_memberships?page_token=MEM2"
    vendor.on(
        is_path("/organization_memberships"), json_page(load("memberships_p1")["collection"], evil)
    )
    with pytest.raises(ForeignHostError):
        run(profile(), client, **run_kwargs)
    assert all(r.url.host == "proxy.test" for r in vendor.requests)
    assert vendor.paths().count("/organization_memberships") == 1


def test_repeated_cursor_stops_run(vendor, client, run_kwargs):
    loop = REAL_NEXT  # page 2 points back at MEM2
    vendor.on(
        is_path("/organization_memberships", "MEM2"),
        json_page(load("memberships_p2")["collection"], loop),
    )
    with pytest.raises(RepeatedCursorError):
        run(profile(), client, **run_kwargs)
    assert vendor.paths().count("/organization_memberships") == 2


def test_duplicate_source_user_id_flagged(vendor, client, run_kwargs):
    p1 = load("memberships_p1")
    vendor.on(
        is_path("/organization_memberships", "MEM2"),
        httpx.Response(200, json={**p1, "pagination": load("memberships_p2")["pagination"]}),
    )
    prof = profile()
    mapped = map_records(
        prof,
        run(prof, client, **run_kwargs),
        tenant_id="t1",
        app_id="calendly",
        connector_version="v1",
    )
    dupes = [f for f in mapped.flags if f["kind"] == "duplicate_source_user_id"]
    assert [d["source_user_id"] for d in dupes] == ["00000000-0000-4000-8000-0000000000b1"]
    members = [u for u in mapped.users if u.provenance.endpoint == "/organization_memberships"]
    assert len(members) == 2  # first kept, duplicate not counted twice


def test_member_also_pending_invitation_flagged(client, run_kwargs):
    prof = profile()
    mapped = map_records(
        prof,
        run(prof, client, **run_kwargs),
        tenant_id="t1",
        app_id="calendly",
        connector_version="v1",
    )
    flags = [f for f in mapped.flags if f["kind"] == "member_also_invited"]
    assert [f["email"] for f in flags] == ["bob@example.com"]
    # still separate entities: one membership, one invitation
    bob = [u for u in mapped.users if u.email == "bob@example.com"]
    assert sorted(u.status.value for u in bob) == ["active", "invited"]


def test_org_param_in_query_survives_rewrite():
    out = httpx.URL(rewrite_next(REAL_NEXT, VENDOR, PROXY))
    assert out.params["organization"] == ORG
