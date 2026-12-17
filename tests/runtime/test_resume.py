"""Criterion 9: paging position saved; a resumed run equals an uninterrupted one."""

import json
import random

import httpx
import pytest

from ce_runtime.client import Client
from ce_runtime.errors import UpstreamError
from ce_runtime.steps import Checkpoint, run

from .conftest import PROXY, WINDOW, FakeClock, Vendor, is_path, profile

TOKEN = "tok-SECRET-123456"


def _client(vendor):
    return Client(
        PROXY,
        transport=httpx.MockTransport(vendor.handler),
        headers={"Authorization": f"Bearer {TOKEN}"},
    )


def _kw():
    clock = FakeClock()
    return dict(window=WINDOW, clock=clock, sleep=clock.sleep, rng=random.Random(7))


def _interrupted():
    broken = Vendor()
    broken.on(is_path("/organization_memberships", "MEM3"), *[httpx.Response(502)] * 5)
    with pytest.raises(UpstreamError) as e:
        run(profile(), _client(broken), **_kw())
    return e.value.checkpoint


def test_checkpoint_holds_position_and_records_only():
    cp = _interrupted()
    assert cp.step_id == "members"
    assert "page_token=MEM3" in cp.cursor
    assert len(cp.records["members"]) == 2
    dumped = json.dumps(cp.to_dict())
    assert TOKEN not in dumped
    assert "authorization" not in dumped.lower()
    assert "headers" not in cp.to_dict()
    assert not cp.cursor.startswith("http")  # host-free: resumes on any base URL


def test_checkpoint_round_trips_json():
    cp = _interrupted()
    assert Checkpoint.from_dict(json.loads(json.dumps(cp.to_dict()))) == cp


def test_resumed_run_equals_uninterrupted_run():
    full = run(profile(), _client(Vendor()), **_kw())
    cp = Checkpoint.from_dict(json.loads(json.dumps(_interrupted().to_dict())))
    healthy = Vendor()
    resumed = run(profile(), _client(healthy), checkpoint=cp, **_kw())
    assert resumed.records == full.records
    assert resumed.entity_results == full.entity_results
    assert resumed.coverage == full.coverage
    # nothing re-fetched before the saved position, so no record is counted twice
    assert "/users/me" not in healthy.paths()
    members = [q for q in healthy.requests if q.url.path == "/organization_memberships"]
    assert [q.url.params.get("page_token") for q in members] == ["MEM3"]
    uris = [m["user"]["uri"] for m in resumed.records["members"]]
    assert len(uris) == len(set(uris)) == 3
