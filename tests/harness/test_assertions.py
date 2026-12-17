"""Replay assertions: provenance, pagination, counts and entity results, on replayed recordings."""

import copy

import httpx

from ce_runtime.client import Client
from ce_runtime.mappings import map_records
from ce_runtime.steps import run
from harness.assertions import (
    check_all,
    check_counts,
    check_entity_results,
    check_pagination,
    check_provenance,
    run_job,
)
from tests.harness.conftest import calendly_profile, record_into
from tests.runtime.conftest import VENDOR, Vendor, forbidden, is_path


def replayed(replay, run_kwargs):
    p = calendly_profile()
    result = run(p, replay, **run_kwargs)
    mapped = map_records(p, result, tenant_id="t", app_id="a", connector_version="v1")
    return p, result, mapped, replay.egress.exchanges


def test_all_checks_pass_on_a_clean_replay(replay, run_kwargs):
    p, result, mapped, exchanges = replayed(replay, run_kwargs)
    checks = check_all(p, result, mapped, exchanges)
    assert {c.name for c in checks} == {"provenance", "pagination", "counts", "entity_results"}
    assert all(c.ok for c in checks), [c for c in checks if not c.ok]


def test_provenance_catches_an_id_or_email_not_in_any_body(replay, run_kwargs):
    p, result, mapped, exchanges = replayed(replay, run_kwargs)
    assert check_provenance(mapped, exchanges).ok
    forged = copy.deepcopy(mapped)
    forged.users[0] = forged.users[0].model_copy(update={"email": "ghost@nowhere.test"})
    bad = check_provenance(forged, exchanges)
    assert not bad.ok and "ghost@nowhere.test" in bad.detail
    forged = copy.deepcopy(mapped)
    forged.users[1] = forged.users[1].model_copy(update={"source_user_id": "invented-id"})
    assert not check_provenance(forged, exchanges).ok


def test_provenance_checks_usage_user_refs(replay, run_kwargs):
    p, result, mapped, exchanges = replayed(replay, run_kwargs)
    forged = copy.deepcopy(mapped)
    forged.usage[0] = forged.usage[0].model_copy(update={"user_ref": "nobody"})
    assert not check_provenance(forged, exchanges).ok


def test_pagination_catches_an_unfollowed_next_page(replay, run_kwargs):
    p, result, mapped, exchanges = replayed(replay, run_kwargs)
    assert check_pagination(p, exchanges).ok
    dropped = [e for e in exchanges if "page_token=MEM3" not in e.query]
    bad = check_pagination(p, dropped)
    assert not bad.ok and "MEM3" in bad.detail


def test_counts_out_equals_seen_minus_filters(replay, run_kwargs):
    p, result, mapped, exchanges = replayed(replay, run_kwargs)
    assert check_counts(p, result, mapped, exchanges).ok
    short = copy.deepcopy(result)
    short.records["members"].pop()
    assert not check_counts(p, short, mapped, exchanges).ok
    fewer = copy.deepcopy(mapped)
    fewer.users.pop()
    assert not check_counts(p, result, fewer, exchanges).ok


def test_counts_accept_documented_filters(tmp_path, run_kwargs):
    """A duplicate member is dropped and flagged; that filter is documented, so counts pass."""
    vendor = Vendor()
    from tests.runtime.conftest import load

    page = load("memberships_p3")
    page["collection"].append(copy.deepcopy(load("memberships_p1")["collection"][0]))
    vendor.on(is_path("/organization_memberships", "MEM3"), httpx.Response(200, json=page))
    rec = record_into(tmp_path, vendor)
    replay = Client.for_vendor(VENDOR, mode="replay", recordings_dir=rec)
    p, result, mapped, exchanges = replayed(replay, run_kwargs)
    assert any(f["kind"] == "duplicate_source_user_id" for f in mapped.flags)
    assert check_counts(p, result, mapped, exchanges).ok


def test_entity_results_verified_on_a_clean_run(replay, run_kwargs):
    out = run_job(calendly_profile(), replay, **run_kwargs)
    assert out.state == "PUBLISHED" and out.published
    assert out.entity_results == {
        "members": "verified",
        "invitations": "verified",
        "scheduled_events": "verified",
    }
    assert all(c.ok for c in out.checks)
    assert out.users_total == 5


def test_entity_results_unverified_and_forbidden_from_recordings(tmp_path, run_kwargs):
    vendor = Vendor()
    empty = {"collection": [], "pagination": {"count": 0, "next_page": None}}
    vendor.on(lambda r: r.url.path.endswith("/invitations"), httpx.Response(200, json=empty))
    vendor.on(lambda r: r.url.path == "/organization_memberships", forbidden())
    rec = record_into(tmp_path, vendor)
    replay = Client.for_vendor(VENDOR, mode="replay", recordings_dir=rec)
    out = run_job(calendly_profile(), replay, **run_kwargs)
    assert out.entity_results["invitations"] == "unverified"  # 200 empty, never zero
    assert out.entity_results["members"] == "forbidden"
    assert out.coverage == "partial"
    assert out.users_total is None  # unknown, not 0
    assert check_entity_results(calendly_profile(), out.entity_results, replay.egress.exchanges).ok


def test_entity_results_check_catches_a_mislabel(replay, run_kwargs):
    out = run_job(calendly_profile(), replay, **run_kwargs)
    wrong = {**out.entity_results, "members": "unverified"}
    assert not check_entity_results(calendly_profile(), wrong, replay.egress.exchanges).ok


def test_a_failed_check_blocks_publishing(replay, run_kwargs, monkeypatch):
    import harness.assertions as a

    monkeypatch.setattr(a, "check_provenance", lambda *_: a.Check("provenance", False, "forged"))
    out = run_job(calendly_profile(), replay, **run_kwargs)
    assert not out.published and out.state == "HELD_FOR_REVIEW"
