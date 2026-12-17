"""Criterion 6: docs/api.md is the contract T07 implements and T08 builds fixtures from."""

import re
from pathlib import Path

import pytest

API_MD = Path(__file__).resolve().parents[1] / "docs" / "api.md"

# The REST surface in docs/architecture.md section 9.
REQUIRED_ENDPOINTS = [
    ("POST", "/jobs"),
    ("GET", "/jobs"),
    ("GET", "/jobs/{id}"),
    ("POST", "/jobs/{id}/token"),
    ("POST", "/jobs/{id}/connection-test"),
    ("GET", "/jobs/{id}/plan"),
    ("POST", "/jobs/{id}/approvals/plan"),
    ("GET", "/jobs/{id}/results"),
    ("POST", "/jobs/{id}/approvals/results"),
    ("GET", "/jobs/{id}/detail"),
    ("GET", "/jobs/{id}/trace"),
    ("GET", "/jobs/{id}/events"),
]
SSE_EVENTS = ["stage", "request", "page", "fault", "state", "error"]
ENTITY_RESULTS = ["verified", "unverified", "forbidden", "failed"]


@pytest.fixture(scope="module")
def doc():
    assert API_MD.exists(), "docs/api.md is missing"
    return API_MD.read_text()


def _endpoint_section(doc, method, path):
    m = re.search(rf"^### `{method} {re.escape(path)}`\s*$", doc, re.M)
    assert m, f"no heading for {method} {path}"
    nxt = re.search(r"^#{2,3} ", doc[m.end() :], re.M)
    return doc[m.end() : m.end() + nxt.start()] if nxt else doc[m.end() :]


@pytest.mark.parametrize("method,path", REQUIRED_ENDPOINTS)
def test_endpoint_has_request_and_response(doc, method, path):
    sec = _endpoint_section(doc, method, path)
    assert "Response" in sec, f"{method} {path}: no response documented"
    assert "```json" in sec or "text/event-stream" in sec, f"{method} {path}: no JSON example"
    if method == "POST":
        assert "Request" in sec, f"{method} {path}: no request documented"


@pytest.mark.parametrize("event", SSE_EVENTS)
def test_sse_event_documented(doc, event):
    assert re.search(rf"^#### `{event}`\s*$", doc, re.M), f"SSE event {event} not documented"


def test_error_shape_documented(doc):
    assert re.search(r"^## Errors\s*$", doc, re.M)
    assert '"error"' in doc and '"code"' in doc and '"message"' in doc


def test_entity_results_are_distinct(doc):
    for r in ENTITY_RESULTS:
        assert f'"{r}"' in doc


def test_token_is_write_only(doc):
    sec = _endpoint_section(doc, "POST", "/jobs/{id}/token")
    assert "never returned" in sec.lower()
