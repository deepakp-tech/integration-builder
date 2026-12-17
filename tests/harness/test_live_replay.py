"""Offline: replay the saved live Calendly recordings and run every assertion on them."""

import json
import re
from pathlib import Path

import pytest

from ce_runtime.client import Client
from harness.assertions import run_job
from harness.record import with_page_size
from tests.harness.conftest import calendly_profile

LIVE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "calendly" / "live"
META = LIVE_DIR / "meta.json"
pytestmark = pytest.mark.skipif(not META.exists(), reason="live recordings not saved yet")

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def test_live_recordings_replay_and_pass_every_check():
    meta = json.loads(META.read_text())
    p = with_page_size(calendly_profile())
    replay = Client.for_vendor(p["base_url"], mode="replay", recordings_dir=LIVE_DIR)
    out = run_job(p, replay, window=tuple(meta["window"]))
    assert out.error is None, out.message
    assert all(c.ok for c in out.checks), [c for c in out.checks if not c.ok]
    assert out.entity_results == meta["entity_results"]


def test_live_recordings_hold_no_token_or_real_email():
    for f in LIVE_DIR.glob("*.json"):
        text = f.read_text()
        assert "Bearer" not in text and "eyJ" not in text, f.name  # Calendly PATs are JWTs
        for email in EMAIL.findall(text):
            assert email.endswith("@example.com"), f"{f.name}: unscrubbed email"
        data = json.loads(text)
        if "request" in data:
            assert "headers" not in data["request"]


UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
REAL_ID_HASHES = LIVE_DIR.parent / "live_real_ids.sha256.json"


def test_no_real_id_from_any_live_recording_remains():
    import hashlib

    from harness.record import ALIAS_ID

    real = set(json.loads(REAL_ID_HASHES.read_text())["sha256"])
    assert real  # the hashes of the original recording's IDs are on file
    for f in LIVE_DIR.glob("*.json"):
        text = f.read_text()
        ids = [u.lower() for u in UUID.findall(text)]
        # Booleans only: a failing assert on the ID itself would print it.
        unaliased = sum(1 for u in ids if not ALIAS_ID.fullmatch(u))
        known_real = sum(1 for u in ids if hashlib.sha256(u.encode()).hexdigest() in real)
        assert unaliased == 0, f"{f.name}: {unaliased} un-aliased IDs"
        assert known_real == 0, f"{f.name}: {known_real} real IDs"


def test_live_usage_maps_to_proxy_usage_metrics():
    meta = json.loads(META.read_text())
    p = with_page_size(calendly_profile())
    replay = Client.for_vendor(p["base_url"], mode="replay", recordings_dir=LIVE_DIR)
    out = run_job(p, replay, window=tuple(meta["window"]))
    assert out.mapped is not None
    # The live recording comes from a Calendly trial account, which returns no meetings, and a
    # re-record may or may not have any. Both cases are checked: with events, usage must map to
    # proxy metrics; without, the entity is "unverified" (200 empty) and no zero-valued metric is
    # invented, because empty is not zero (hard rule 7).
    if out.result is not None and out.result.records.get("scheduled_events"):
        assert out.entity_results["scheduled_events"] == "verified"
        assert out.mapped.usage
        assert all(m.is_proxy for m in out.mapped.usage)
        assert all(m.metric == "scheduled_events_hosted" for m in out.mapped.usage)
    else:
        assert out.entity_results["scheduled_events"] == "unverified"
        assert not any(m.value == 0 for m in out.mapped.usage)
