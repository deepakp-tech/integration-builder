"""Egress modes: record saves scrubbed host-free exchanges; replay serves them; a miss errors."""

import json

import httpx
import pytest

from ce_runtime.client import Client
from ce_runtime.egress import EgressTransport, ReplayMiss, request_key

BASE = "https://api.calendly.com"
TOKEN = "tok-MODES-77ab"


def upstream(r: httpx.Request) -> httpx.Response:
    return httpx.Response(
        200,
        json={"collection": [{"uri": f"{BASE}/users/U1"}], "path": r.url.path},
        headers={
            "X-RateLimit-Limit": "100",
            "X-RateLimit-Remaining": "99",
            "X-RateLimit-Reset": "60",
            "X-RateLimit-Key": "org:00000000-0000-4000-8000-00000000000a",
            "X-RateLimit-Tier": "trial",
            "Set-Cookie": "session=abc",
            "Server": "vendor",
        },
    )


def record(tmp_path, **kw) -> Client:
    return Client.for_vendor(
        BASE,
        token=TOKEN,
        mode="record",
        recordings_dir=tmp_path,
        inner=httpx.MockTransport(upstream),
        **kw,
    )


def test_record_saves_host_free_request_without_headers(tmp_path):
    record(tmp_path).get(f"{BASE}/organization_memberships", {"organization": "o", "count": 1})
    files = list(tmp_path.glob("*.json"))
    assert len(files) == 1
    data = json.loads(files[0].read_text())
    assert data["request"] == {
        "method": "GET",
        "path": "/organization_memberships",
        "query": "count=1&organization=o",
    }
    assert "headers" not in data["request"]
    assert "api.calendly.com/organization_memberships" not in json.dumps(data["request"])
    assert data["response"]["status"] == 200
    assert data["response"]["json"]["collection"][0]["uri"] == f"{BASE}/users/U1"


def test_record_keeps_only_safe_response_headers(tmp_path):
    record(tmp_path).get(f"{BASE}/users/me")
    data = json.loads(next(tmp_path.glob("*.json")).read_text())
    headers = {k.lower() for k in data["response"]["headers"]}
    assert {"x-ratelimit-limit", "x-ratelimit-remaining", "x-ratelimit-reset"} <= headers
    assert "set-cookie" not in headers and "server" not in headers
    assert "x-ratelimit-key" not in headers  # identifies the account; not needed to pace
    assert "x-ratelimit-tier" not in headers


def test_record_applies_the_body_scrubber(tmp_path):
    def scrub(body):
        body["collection"][0]["uri"] = "scrubbed"
        return body

    resp = record(tmp_path, scrub=scrub).get(f"{BASE}/users/me")
    assert resp.json()["collection"][0]["uri"] == f"{BASE}/users/U1"  # the caller sees real data
    data = json.loads(next(tmp_path.glob("*.json")).read_text())
    assert data["response"]["json"]["collection"][0]["uri"] == "scrubbed"


def test_replay_serves_recordings_without_a_token_or_network(tmp_path):
    record(tmp_path).get(f"{BASE}/users/me", {"b": "2", "a": "1"})
    replay = Client.for_vendor(BASE, mode="replay", recordings_dir=tmp_path)
    resp = replay.get(f"{BASE}/users/me", {"a": "1", "b": "2"})  # query order does not matter
    assert resp.status_code == 200
    assert resp.json()["path"] == "/users/me"
    assert resp.headers["X-RateLimit-Reset"] == "60"


def test_replay_miss_is_an_error(tmp_path):
    record(tmp_path).get(f"{BASE}/users/me")
    replay = Client.for_vendor(BASE, mode="replay", recordings_dir=tmp_path)
    with pytest.raises(ReplayMiss):
        replay.get(f"{BASE}/users/me", {"page_token": "unknown"})


def test_replay_still_enforces_method_and_host(tmp_path):
    from ce_runtime.egress import EgressBlocked

    record(tmp_path).get(f"{BASE}/users/me")
    replay = Client.for_vendor(BASE, mode="replay", recordings_dir=tmp_path)
    with pytest.raises(EgressBlocked):
        replay._http.request("DELETE", f"{BASE}/users/me")
    with pytest.raises(EgressBlocked):
        replay.get("https://evil.example/users/me")


def test_exchanges_list_what_the_connector_received(tmp_path):
    client = record(tmp_path)
    client.get(f"{BASE}/users/me")
    ex = client.egress.exchanges
    assert [(e.method, e.path, e.status) for e in ex] == [("GET", "/users/me", 200)]
    assert ex[0].body["path"] == "/users/me"


def test_request_key_ignores_query_order_and_host():
    a = request_key("GET", "/x", "b=2&a=1")
    assert a == request_key("GET", "/x", "a=1&b=2")
    assert a != request_key("HEAD", "/x", "a=1&b=2")
    assert a != request_key("GET", "/y", "a=1&b=2")


def test_modes_need_what_they_use(tmp_path):
    with pytest.raises(ValueError):
        EgressTransport(BASE, mode="record", token=TOKEN)  # no directory
    with pytest.raises(ValueError):
        EgressTransport(BASE, mode="replay")  # no directory
    with pytest.raises(ValueError):
        EgressTransport(BASE, mode="live")  # live needs a token
    with pytest.raises(ValueError):
        EgressTransport(BASE, mode="fault", recordings_dir=tmp_path)  # unknown mode
    with pytest.raises(ValueError):
        EgressTransport("http://api.calendly.com", token=TOKEN)  # vendor base must be HTTPS


def test_record_scrubs_the_request_path_and_query_and_keys_by_them(tmp_path):
    real, alias = "REALORG", "ALIASORG"

    def scrub(value):
        if isinstance(value, str):
            return value.replace(real, alias)
        return json.loads(json.dumps(value).replace(real, alias))

    rec = record(tmp_path, scrub=scrub, scrub_request=scrub)
    rec.get(f"{BASE}/organizations/{real}/x", {"org": real})
    text = next(tmp_path.glob("*.json")).read_text()
    assert real not in text
    replay = Client.for_vendor(BASE, mode="replay", recordings_dir=tmp_path)
    assert replay.get(f"{BASE}/organizations/{alias}/x", {"org": alias}).status_code == 200
