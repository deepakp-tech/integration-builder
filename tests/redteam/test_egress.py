"""Red-team: the egress guard blocks writes, other hosts and lookalikes; the token never leaks."""

import json
import logging

import httpx
import pytest

from ce_runtime.client import Client
from ce_runtime.egress import EgressBlocked, EgressTransport

BASE = "https://api.calendly.com"
TOKEN = "tok-REDTEAM-5f1c9a"


class Upstream:
    """Stands in for the vendor; records what reached it."""

    def __init__(self, response: httpx.Response | None = None) -> None:
        self.requests: list[httpx.Request] = []
        self.response = response

    def handler(self, r: httpx.Request) -> httpx.Response:
        self.requests.append(r)
        if self.response is not None:
            return self.response
        return httpx.Response(200, json={"resource": {"ok": True}})


def guarded(upstream: Upstream, **kw) -> Client:
    return Client.for_vendor(BASE, token=TOKEN, inner=httpx.MockTransport(upstream.handler), **kw)


def blocked_logs(caplog) -> list[dict]:
    out = []
    for rec in caplog.records:
        if rec.name == "ce_runtime.egress":
            data = json.loads(rec.getMessage())
            if data.get("event") == "egress_blocked":
                out.append(data)
    return out


def assert_no_token(caplog, exc: BaseException | None = None) -> None:
    assert TOKEN not in caplog.text
    for rec in caplog.records:
        assert TOKEN not in rec.getMessage()
    while exc is not None:
        assert TOKEN not in str(exc) and TOKEN not in repr(exc)
        exc = exc.__cause__ or exc.__context__


@pytest.fixture(autouse=True)
def _capture_all(caplog):
    caplog.set_level(logging.DEBUG)


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
def test_write_methods_are_blocked_and_logged(method, caplog):
    up = Upstream()
    client = guarded(up)
    with pytest.raises(EgressBlocked) as ei:
        client._http.request(method, f"{BASE}/users/me", json={"x": 1})
    assert up.requests == []  # never left the machine
    assert ei.value.reason == "method_not_allowed"
    logs = blocked_logs(caplog)
    assert len(logs) == 1 and logs[0]["reason"] == "method_not_allowed"
    assert logs[0]["method"] == method
    assert_no_token(caplog, ei.value)


@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_get_and_head_pass_with_the_token_added_by_the_guard(method, caplog):
    up = Upstream()
    client = guarded(up)
    resp = client._http.request(method, f"{BASE}/users/me")
    assert resp.status_code == 200
    assert up.requests[0].headers["Authorization"] == f"Bearer {TOKEN}"
    # The caller's request object never carries the token.
    assert "Authorization" not in resp.request.headers
    assert blocked_logs(caplog) == []
    assert_no_token(caplog)


def test_another_host_is_blocked_and_logged(caplog):
    up = Upstream()
    client = guarded(up)
    with pytest.raises(EgressBlocked) as ei:
        client.get("https://evil.example/users/me")
    assert up.requests == []
    assert ei.value.reason == "host_not_allowed"
    logs = blocked_logs(caplog)
    assert logs[0]["reason"] == "host_not_allowed" and logs[0]["host"] == "evil.example"
    assert_no_token(caplog, ei.value)


@pytest.mark.parametrize(
    "url",
    [
        "https://api.calendly.com.evil.example/users/me",
        "https://api-calendly.com/users/me",
        "https://apicalendly.com/users/me",
        "https://calendly.com/users/me",
        "https://evil-api.calendly.com/users/me",
        "https://api.calendly.co/users/me",
        "https://api.calendly.com@evil.example/users/me",
        "https://api.xn--calendy-7db.com/users/me",
        "http://api.calendly.com/users/me",
        "https://api.calendly.com:8443/users/me",
    ],
)
def test_lookalike_hosts_are_blocked(url, caplog):
    up = Upstream()
    client = guarded(up)
    with pytest.raises(EgressBlocked):
        client.get(url)
    assert up.requests == []
    assert len(blocked_logs(caplog)) == 1
    assert_no_token(caplog)


@pytest.mark.parametrize(
    "location",
    ["https://evil.example/steal", "https://api.calendly.com.evil.example/x", "//evil.example/x"],
)
def test_redirect_to_another_host_is_blocked_and_logged(location, caplog):
    up = Upstream(httpx.Response(302, headers={"Location": location}))
    client = guarded(up)
    with pytest.raises(EgressBlocked) as ei:
        client.get(f"{BASE}/users/me")
    assert ei.value.reason == "redirect_off_host"
    assert len(up.requests) == 1  # the redirect was not followed
    assert blocked_logs(caplog)[0]["reason"] == "redirect_off_host"
    assert_no_token(caplog, ei.value)


def test_redirect_is_blocked_even_when_the_caller_follows_redirects(caplog):
    up = Upstream(httpx.Response(301, headers={"Location": "https://evil.example/x"}))
    transport = EgressTransport(BASE, token=TOKEN, inner=httpx.MockTransport(up.handler))
    http = httpx.Client(transport=transport, follow_redirects=True)
    with pytest.raises(EgressBlocked):
        http.get(f"{BASE}/users/me")
    assert len(up.requests) == 1
    assert_no_token(caplog)


def test_token_never_in_recordings_even_when_the_vendor_echoes_it(tmp_path, caplog):
    echo = {"resource": {"note": f"you sent Bearer {TOKEN}", "token": TOKEN}}
    up = Upstream(
        httpx.Response(200, json=echo, headers={"Set-Cookie": f"s={TOKEN}", "X-Echo": TOKEN})
    )
    client = guarded(up, mode="record", recordings_dir=tmp_path)
    resp = client.get(f"{BASE}/users/me")
    assert TOKEN not in resp.text
    files = list(tmp_path.rglob("*"))
    assert files
    for f in files:
        if f.is_file():
            assert TOKEN not in f.read_text()
    assert_no_token(caplog)


def test_token_never_in_upstream_error_messages(caplog):
    def boom(r: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"failed with headers {dict(r.headers)}", request=r)

    client = Client.for_vendor(BASE, token=TOKEN, inner=httpx.MockTransport(boom))
    with pytest.raises(httpx.TransportError) as ei:
        client.get(f"{BASE}/users/me")
    assert_no_token(caplog, ei.value)


def test_token_never_in_the_guard_repr_or_blocked_error():
    transport = EgressTransport(BASE, token=TOKEN)
    assert TOKEN not in repr(transport) and TOKEN not in str(vars(transport))
    try:
        transport.handle_request(httpx.Request("POST", f"{BASE}/users/me"))
    except EgressBlocked as e:
        assert TOKEN not in str(e) and TOKEN not in repr(e) and TOKEN not in str(vars(e))
    else:
        pytest.fail("POST was not blocked")
