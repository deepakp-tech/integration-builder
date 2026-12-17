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
