"""Live: one record run against Calendly with the admin token, page size 1, saved scrubbed.

Reads CALENDLY_ADMIN_TOKEN from the environment. GET only, enforced by the egress guard.
Writes tests/fixtures/calendly/live/ (recordings + meta.json), then replays them.
"""

import json
import os
import shutil
import time
from pathlib import Path

import pytest

from ce_runtime.client import Client
from ce_runtime.steps import default_window
from harness.assertions import run_job
from harness.record import Pseudonymizer, reset_header_report, with_page_size
from tests.harness.conftest import calendly_profile

pytestmark = pytest.mark.live
LIVE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "calendly" / "live"


def test_record_calendly_live_then_replay():
    token = os.environ.get("CALENDLY_ADMIN_TOKEN")
    if not token:
        pytest.fail("CALENDLY_ADMIN_TOKEN is not set")
    p = with_page_size(calendly_profile())
    window = default_window(time.time)
    if LIVE_DIR.exists():
        shutil.rmtree(LIVE_DIR)
    LIVE_DIR.mkdir(parents=True)

    live = Client.for_vendor(
        p["base_url"], token=token, mode="record", recordings_dir=LIVE_DIR, scrub=Pseudonymizer()
    )
    out = run_job(p, live, window=window)
    reset = reset_header_report(LIVE_DIR, p["rate_limit"]["reset_header"])
    meta = {
        "window": list(window),
        "page_size": p["pagination"]["sandbox_page_size"],
        "requests": len(live.egress.exchanges),
        "state": out.state,
        "entity_results": out.entity_results,
        "reset_header": reset,
    }
    (LIVE_DIR / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print("\nLIVE", json.dumps(meta, indent=2))
    if out.error is not None:
        print("LIVE error:", type(out.error).__name__, out.error)

    for f in LIVE_DIR.rglob("*"):
        if f.is_file():
            leaked = token in f.read_text()  # no assert on the token itself: pytest would print it
            assert not leaked, f"token found in {f.name}"

    replay = Client.for_vendor(p["base_url"], mode="replay", recordings_dir=LIVE_DIR)
    again = run_job(p, replay, window=window)
    print("REPLAY", again.state, again.entity_results, [(c.name, c.ok) for c in again.checks])
    assert out.error is None, out.message
    assert all(c.ok for c in again.checks), [c for c in again.checks if not c.ok]
