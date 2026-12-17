"""The fault suite on replayed recordings: five cases, judged honestly."""

import httpx

from ce_runtime.client import Client
from harness.assertions import run_job
from harness.suite import run_fault_suite
from tests.harness.conftest import calendly_profile, record_into
from tests.runtime.conftest import VENDOR, WINDOW, Vendor, json_page, load


def baseline(profile, recordings, run_kwargs):
    client = Client.for_vendor(VENDOR, mode="replay", recordings_dir=recordings)
    out = run_job(profile, client, **run_kwargs)
    assert out.published
    return out, client.transport.exchanges


def suite(profile, recordings, run_kwargs):
    out, exchanges = baseline(profile, recordings, run_kwargs)
    return run_fault_suite(
        profile, VENDOR, recordings, out, exchanges, window=WINDOW, app="Calendly"
    )


def test_all_five_cases_pass_on_the_reference_recordings(recordings, run_kwargs):
    results = suite(calendly_profile(), recordings, run_kwargs)
    assert [r["name"] for r in results] == [
        "server_error_mid_page",
        "forbidden",
        "token_rejected",
        "rate_limited",
        "repeated_cursor",
    ]
    assert [r["result"] for r in results] == ["passed"] * 5, results
    assert results[0]["technical"] == {
        "path": "/organization_memberships",
        "page": 2,
        "status": 500,
    }


def test_mid_page_cases_are_not_tried_when_there_is_one_page(tmp_path, run_kwargs):
    vendor = Vendor()
    rows = [m for p in ("p1", "p2", "p3") for m in load(f"memberships_{p}")["collection"]]
    vendor.on(lambda r: r.url.path == "/organization_memberships", json_page(rows))
    recordings = record_into(tmp_path / "rec", vendor)
    results = {r["name"]: r for r in suite(calendly_profile(), recordings, run_kwargs)}
    for name in ("server_error_mid_page", "rate_limited", "repeated_cursor"):
        assert results[name]["result"] == "not_tried"  # unknown, never "passed"
        assert results[name]["message"]
    assert results["forbidden"]["result"] == "passed"
    assert results["token_rejected"]["result"] == "passed"


def test_forbidden_reported_as_failed_does_not_pass(recordings, run_kwargs):
    profile = calendly_profile()
    for step in profile["steps"]:
        if step["id"] == "members":
            step["on_403"] = "fail"  # a 403 now fails the step instead of marking it forbidden
    results = {r["name"]: r for r in suite(profile, recordings, run_kwargs)}
    assert results["forbidden"]["result"] == "failed"
    assert results["forbidden"]["message"]


def test_the_suite_never_reaches_the_network(recordings, run_kwargs, monkeypatch):
    def refuse(*_a, **_kw):
        raise AssertionError("network used")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", refuse)
    results = suite(calendly_profile(), recordings, run_kwargs)
    assert len(results) == 5
