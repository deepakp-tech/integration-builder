"""Criterion 8: one JSON log line per request with all 7 fields, and no token."""

import json
import logging

import httpx

from ce_runtime.client import Client
from ce_runtime.steps import run

from .conftest import PROXY, forbidden, is_org_events, is_path, profile

FIELDS = {"run_id", "step", "endpoint", "status", "records", "retries", "duration_ms"}
TOKEN = "tok-SECRET-123456"


def _lines(caplog):
    return [json.loads(r.getMessage()) for r in caplog.records if r.name == "ce_runtime"]


def test_one_line_per_request_with_all_fields(vendor, client, run_kwargs, caplog):
    with caplog.at_level(logging.INFO, logger="ce_runtime"):
        run(profile(), client, run_id="run-1", **run_kwargs)
    lines = _lines(caplog)
    assert len(lines) == len(vendor.requests) == 7
    for line in lines:
        assert FIELDS <= set(line)
        assert line["run_id"] == "run-1"
    members = [x for x in lines if x["step"] == "members"]
    assert [x["records"] for x in members] == [1, 1, 1]
    assert members[0]["endpoint"] == "/organization_memberships"
    assert members[0]["status"] == 200


def test_retries_counted_on_one_line(vendor, client, run_kwargs, caplog):
    vendor.on(is_path("/organization_memberships"), httpx.Response(500))
    with caplog.at_level(logging.INFO, logger="ce_runtime"):
        run(profile(), client, **run_kwargs)
    first = next(x for x in _lines(caplog) if x["step"] == "members")
    assert first["retries"] == 1 and first["status"] == 200
    assert len(_lines(caplog)) == 7


def test_forbidden_request_logged(vendor, client, run_kwargs, caplog):
    vendor.on(is_org_events, forbidden())
    with caplog.at_level(logging.INFO, logger="ce_runtime"):
        run(profile(), client, **run_kwargs)
    org = next(x for x in _lines(caplog) if x["step"] == "scheduled_events")
    assert org["status"] == 403 and org["records"] == 0


def test_no_token_in_logs(vendor, run_kwargs, caplog):
    client = Client(
        PROXY,
        transport=httpx.MockTransport(vendor.handler),
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    with caplog.at_level(logging.DEBUG):
        run(profile(), client, **run_kwargs)
    assert caplog.records
    assert all(TOKEN not in r.getMessage() for r in caplog.records)
    assert "authorization" not in caplog.text.lower()
