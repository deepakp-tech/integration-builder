"""Render: config to readable Python importing ce_runtime; deterministic; hash of config + code."""

import copy
import hashlib
import json
import random
from pathlib import Path

import httpx
import pytest

from builder.render import canonical_config, connector_hash, render
from ce_runtime.client import Client
from ce_runtime.steps import run
from tests.runtime.conftest import VENDOR, WINDOW, FakeClock, Vendor

FIX = Path(__file__).resolve().parents[1] / "fixtures"


def profile() -> dict:
    return json.loads((FIX / "calendly_profile.json").read_text())


def reordered(value):
    """Same config, every dict's keys in reverse insertion order."""
    if isinstance(value, dict):
        return {k: reordered(value[k]) for k in reversed(list(value))}
    if isinstance(value, list):
        return [reordered(v) for v in value]
    return value


def load_module(code: str) -> dict:
    ns: dict = {"__name__": "rendered_connector"}
    exec(compile(code, "rendered_connector.py", "exec"), ns)
    return ns


def test_same_config_gives_byte_identical_code():
    a, b = render(profile()), render(profile())
    assert a.code.encode() == b.code.encode()
    assert a.hash == b.hash


def test_key_order_does_not_change_the_code():
    assert render(reordered(profile())).code == render(profile()).code


def test_hash_is_sha256_of_config_plus_code():
    p = profile()
    out = render(p)
    expected = hashlib.sha256(canonical_config(p).encode() + out.code.encode()).hexdigest()
    assert out.hash == expected == connector_hash(p, out.code)
    assert len(out.hash) == 64


def test_any_config_change_changes_code_and_hash():
    p = profile()
    q = copy.deepcopy(p)
    q["steps"][1]["params"]["count"] = 100
    assert render(q).code != render(p).code
    assert render(q).hash != render(p).hash


def test_code_imports_ce_runtime_and_reads_plainly():
    code = render(profile()).code
    assert "from ce_runtime" in code
    for step in profile()["steps"]:
        assert step["id"] in code
    assert "GET /organization_memberships" in code  # a plain-language step list
    assert code.startswith('"""')
    compile(code, "rendered_connector.py", "exec")


def test_code_has_no_token_or_auth_header():
    code = render(profile()).code.lower()
    assert "authorization" not in code
    assert "bearer " not in code
    assert "os.environ" not in code


def test_rendered_connector_runs_like_the_runtime():
    p = profile()
    ns = load_module(render(p).code)
    assert ns["PROFILE"] == p

    def go(fn):
        vendor, clock = Vendor(), FakeClock()
        client = Client(VENDOR, transport=httpx.MockTransport(vendor.handler))
        kw = dict(window=WINDOW, clock=clock, sleep=clock.sleep, rng=random.Random(3))
        return fn(client, **kw), vendor.paths()

    (direct, direct_paths) = go(lambda c, **kw: run(p, c, **kw))
    (rendered, rendered_paths) = go(ns["run_connector"])
    assert rendered.records == direct.records
    assert rendered.entity_results == direct.entity_results
    assert rendered_paths == direct_paths
    mapped = ns["map_output"](rendered, tenant_id="t", app_id="a", connector_version="v1")
    assert len(mapped.users) == 5


def test_invalid_config_is_refused():
    p = profile()
    p["steps"][0]["method"] = "POST"
    with pytest.raises(ValueError):
        render(p)
