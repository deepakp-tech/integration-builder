"""Shared helpers: a fake clock and an httpx.MockTransport vendor serving synthetic recordings."""

import copy
import json
import random
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from ce_runtime.client import Client

FIX = Path(__file__).resolve().parents[1] / "fixtures"
PROXY = "http://proxy.test"
VENDOR = "https://api.calendly.com"
ORG = f"{VENDOR}/organizations/00000000-0000-4000-8000-00000000000a"
ORG_UUID = "00000000-0000-4000-8000-00000000000a"
ME = f"{VENDOR}/users/00000000-0000-4000-8000-0000000000b1"
WINDOW = ("2026-11-17T00:00:00Z", "2026-12-17T00:00:00Z")
NOW = datetime(2026, 12, 17, 0, 0, tzinfo=UTC).timestamp()


def load(name: str) -> dict:
    return json.loads((FIX / "calendly" / f"{name}.json").read_text())


def profile() -> dict:
    return json.loads((FIX / "calendly_profile.json").read_text())


class FakeClock:
    def __init__(self, start: float = NOW) -> None:
        self.now = start
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def is_org_events(r: httpx.Request) -> bool:
    return r.url.path == "/scheduled_events" and "organization" in r.url.params


def is_self_events(r: httpx.Request) -> bool:
    return r.url.path == "/scheduled_events" and "user" in r.url.params


def is_path(path: str, token: str | None = None):
    def pred(r: httpx.Request) -> bool:
        return r.url.path == path and r.url.params.get("page_token") == token

    return pred


class Vendor:
    """Serves recordings by path and page_token. Rules added with `on` win, once per response."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.rules: list[tuple] = []

    def on(self, pred, *responses) -> None:
        self.rules.append((pred, list(responses)))

    def _default(self, r: httpx.Request) -> httpx.Response:
        token = r.url.params.get("page_token")
        path = r.url.path
        name = None
        if path == "/users/me":
            name = "users_me"
        elif path == "/organization_memberships":
            name = {None: "memberships_p1", "MEM2": "memberships_p2", "MEM3": "memberships_p3"}.get(
                token
            )
        elif path == f"/organizations/{ORG_UUID}/invitations":
            name = "invitations"
        elif is_self_events(r):
            name = "events_self"
        elif is_org_events(r):
            name = {None: "events_org_p1", "EVT2": "events_org_p2"}.get(token)
        if name is None:
            return httpx.Response(404, json={"title": "Resource Not Found"})
        return httpx.Response(200, json=load(name))

    def handler(self, r: httpx.Request) -> httpx.Response:
        self.requests.append(r)
        for pred, responses in self.rules:
            if responses and pred(r):
                resp = responses.pop(0)
                return resp(r) if callable(resp) else copy.deepcopy(resp)
        return self._default(r)

    def paths(self) -> list[str]:
        return [r.url.path for r in self.requests]


@pytest.fixture
def vendor() -> Vendor:
    return Vendor()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def client(vendor) -> Client:
    return Client(PROXY, transport=httpx.MockTransport(vendor.handler))


@pytest.fixture
def run_kwargs(clock):
    return dict(window=WINDOW, clock=clock, sleep=clock.sleep, rng=random.Random(7))


def forbidden() -> httpx.Response:
    return httpx.Response(403, json={"title": "Permission Denied"})


def json_page(collection, next_page=None) -> httpx.Response:
    token = next_page.rsplit("page_token=", 1)[1] if next_page else None
    return httpx.Response(
        200,
        json={
            "collection": collection,
            "pagination": {
                "count": len(collection),
                "next_page": next_page,
                "next_page_token": token,
            },
        },
    )
