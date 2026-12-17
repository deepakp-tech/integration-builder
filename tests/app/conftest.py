"""Orchestrator fixtures: fake model, mocked docs host, vendor replayed through the egress guard."""

import json
import random
from pathlib import Path

import httpx
import pytest

from app.connection import check_token
from app.orchestrator import Deps, Orchestrator
from app.store import connect, init_db
from app.tokens import TokenStore
from ce_runtime.client import Client
from ce_runtime.steps import run
from harness.faults import Fault, FaultTransport
from harness.record import with_page_size
from tests.runtime.conftest import VENDOR, WINDOW, FakeClock, Vendor, json_page, load

FIX = Path(__file__).resolve().parents[1] / "fixtures"
SPEC = (FIX / "calendly_openapi.json").read_bytes()
TOKEN = "tok-APP-9d41e7c2b8"


def calendly_profile() -> dict:
    return json.loads((FIX / "calendly_profile.json").read_text())


MEMBERS = "/organization_memberships"


def own_membership(me_role: str | None):
    """The synthetic vendor ignores ``user=``; serve the caller's own membership for it."""

    def respond(r: httpx.Request) -> httpx.Response:
        me = load("users_me")["resource"]["uri"]
        rows = [m for p in ("p1", "p2", "p3") for m in load(f"memberships_{p}")["collection"]]
        mine = [dict(m) for m in rows if m["user"]["uri"] == me]
        if me_role:
            for m in mine:
                m["role"] = me_role
        return json_page(mine)

    return respond


def record(directory: Path, vendor: Vendor | None = None, me_role: str | None = None) -> Path:
    """Record the synthetic vendor at the sandbox page size, as the orchestrator will request,
    plus the connection test's two lookups."""
    vendor = vendor or Vendor()
    vendor.on(lambda r: r.url.path == MEMBERS and "user" in r.url.params, own_membership(me_role))
    client = Client.for_vendor(
        VENDOR,
        token="tok-recording",
        mode="record",
        recordings_dir=directory,
        inner=httpx.MockTransport(vendor.handler),
    )
    clock = FakeClock()
    run(with_page_size(calendly_profile()), client, window=WINDOW, clock=clock, sleep=clock.sleep)
    check_token(calendly_profile(), client)
    return directory


def docs_handler(r: httpx.Request) -> httpx.Response:
    if r.url.host == "developer.calendly.com" and r.url.path == "/openapi.json":
        return httpx.Response(200, content=SPEC, headers={"content-type": "application/json"})
    return httpx.Response(404)


class VendorFactory:
    """Builds the per-job vendor client (egress replay, optional faults); records its inputs."""

    def __init__(self, recordings: Path, faults: list[Fault] | None = None) -> None:
        self.recordings = recordings
        self.faults = faults or []
        self.calls: list[tuple[str, str | None]] = []
        self.clients: list[Client] = []

    def __call__(self, base_url: str, token: str, job_dir: Path) -> Client:
        self.calls.append((base_url, token))
        client = Client.for_vendor(base_url, mode="replay", recordings_dir=self.recordings)
        if self.faults:
            client = Client(base_url, transport=FaultTransport(client.egress, self.faults))
        self.clients.append(client)
        return client

    def exchanges(self) -> list:
        return [e for c in self.clients for e in c.transport.exchanges]


@pytest.fixture(scope="session")
def recordings(tmp_path_factory) -> Path:
    return record(tmp_path_factory.mktemp("app_recordings"))


@pytest.fixture
def fake_model(monkeypatch):
    monkeypatch.setenv("MODEL_PROVIDER", "fake")
    monkeypatch.setenv("MODEL_NAME", "fake")
    monkeypatch.setenv("FAKE_RECORDINGS_DIR", str(FIX / "model_recordings"))
    monkeypatch.delenv("FALLBACK_PROVIDER", raising=False)
    monkeypatch.delenv("MODEL_PRICE_IN_PER_MTOK", raising=False)
    monkeypatch.delenv("MODEL_PRICE_OUT_PER_MTOK", raising=False)


@pytest.fixture
def vendor_factory(recordings) -> VendorFactory:
    return VendorFactory(recordings)


@pytest.fixture
def make_orchestrator(tmp_path, fake_model):
    def make(factory: VendorFactory, **overrides) -> Orchestrator:
        conn = connect(tmp_path / "app.db")
        init_db(conn)
        clock = FakeClock()
        deps = Deps(
            docs_client=httpx.Client(transport=httpx.MockTransport(docs_handler)),
            vendor_client=factory,
            data_dir=tmp_path / "data",
            window=WINDOW,
            clock=clock,
            sleep=clock.sleep,
            rng=random.Random(5),
            **overrides,
        )
        return Orchestrator(conn, deps, TokenStore())

    return make


@pytest.fixture
def orch(make_orchestrator, vendor_factory) -> Orchestrator:
    return make_orchestrator(vendor_factory)


def to_plan(orch: Orchestrator, token: str | None = TOKEN) -> str:
    job = orch.create_job("Calendly", None)
    orch.build(job)
    if token:
        orch.submit_token(job, token)
    return job
