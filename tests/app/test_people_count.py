"""The count rule compares the expected count with members only; results show members and pending
invitations separately, and an unknown number stays unknown."""

import copy

import httpx
import pytest

from app.orchestrator import CountMismatch
from tests.app.conftest import VendorFactory, record, to_plan
from tests.runtime.conftest import Vendor, forbidden, json_page, load


def approve_and_test(orch, job):
    h = orch.plan(job)["content_hash"]
    orch.approve_plan(job, "approve", h)
    orch.run_test(job)
    return h


def many_invitations(n: int) -> httpx.Response:
    base = load("invitations")["collection"][0]
    rows = []
    for i in range(n):
        row = copy.deepcopy(base)
        row["uri"] = base["uri"][:-3] + f"{i:03x}"
        row["email"] = f"invitee{i}@example.com"
        rows.append(row)
    return json_page(rows)


def test_results_show_members_and_pending_invitations_separately(orch):
    job = to_plan(orch)
    approve_and_test(orch, job)
    assert orch.results(job)["people"] == {"members": 3, "pending_invitations": 2}


def test_count_rule_ignores_pending_invitations(tmp_path, make_orchestrator):
    vendor = Vendor()
    vendor.on(lambda r: r.url.path.endswith("/invitations"), many_invitations(20))
    orch = make_orchestrator(VendorFactory(record(tmp_path / "rec", vendor)))
    job = to_plan(orch)
    h = approve_and_test(orch, job)
    assert orch.results(job)["people"] == {"members": 3, "pending_invitations": 20}
    # 3 members expected: a match, though 23 people were found in all
    out = orch.approve_results(job, "approve", h, {"kind": "exact", "value": 3}, None)
    assert out["count_check"] == "match"


def test_count_mismatch_reports_the_member_count(orch):
    job = to_plan(orch)
    h = approve_and_test(orch, job)
    with pytest.raises(CountMismatch) as e:
        orch.approve_results(job, "approve", h, {"kind": "exact", "value": 40}, None)
    assert e.value.details["actual"] == 3


def test_forbidden_invitations_stay_unknown_and_members_still_count(tmp_path, make_orchestrator):
    vendor = Vendor()
    vendor.on(lambda r: r.url.path.endswith("/invitations"), forbidden())
    orch = make_orchestrator(VendorFactory(record(tmp_path / "rec", vendor)))
    job = to_plan(orch)
    h = approve_and_test(orch, job)
    assert orch.results(job)["people"] == {"members": 3, "pending_invitations": None}
    out = orch.approve_results(job, "approve", h, {"kind": "exact", "value": 3}, None)
    assert out["count_check"] == "match"
