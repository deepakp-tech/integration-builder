"""Record the synthetic Calendly vendor through the egress guard once, then replay it per test."""

import json
import random
from pathlib import Path

import httpx
import pytest

from ce_runtime.client import Client
from ce_runtime.steps import run
from tests.runtime.conftest import VENDOR, WINDOW, FakeClock, Vendor

FIX = Path(__file__).resolve().parents[1] / "fixtures"
TOKEN = "tok-HARNESS-0c3d"


def calendly_profile() -> dict:
    return json.loads((FIX / "calendly_profile.json").read_text())


def record_into(directory: Path, vendor: Vendor | None = None) -> Path:
    """One full run in record mode against the synthetic vendor."""
    vendor = vendor or Vendor()
    client = Client.for_vendor(
        VENDOR,
        token=TOKEN,
        mode="record",
        recordings_dir=directory,
        inner=httpx.MockTransport(vendor.handler),
    )
    clock = FakeClock()
    run(calendly_profile(), client, window=WINDOW, clock=clock, sleep=clock.sleep)
    return directory


@pytest.fixture(scope="session")
def recordings(tmp_path_factory) -> Path:
    return record_into(tmp_path_factory.mktemp("recordings"))


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def replay(recordings) -> Client:
    return Client.for_vendor(VENDOR, mode="replay", recordings_dir=recordings)


@pytest.fixture
def run_kwargs(clock) -> dict:
    return dict(window=WINDOW, clock=clock, sleep=clock.sleep, rng=random.Random(7))
