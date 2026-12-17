"""Live smoke test: the full Calendly flow against a running API at http://localhost:8000.

Run from the repo root with the same environment as the server:

    set -a; . ./.env; set +a; python scripts/smoke_live.py

Needs CALENDLY_ADMIN_TOKEN and CALENDLY_USER_TOKEN. Tokens are never printed.
"""

import json
import os
import sys
import time
from pathlib import Path

import httpx

BASE = "http://localhost:8000/api"
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / os.environ.get("DATA_DIR", "data")
DB = ROOT / os.environ.get("DATABASE_URL", "sqlite:///./data/app.db").removeprefix("sqlite:///")

STOP_STATES = {
    "AWAITING_RESULTS_APPROVAL",
    "READY",
    "FAILED",
    "NEEDS_SPEC",
    "PAUSED_AUTH",
    "PAUSED_PERMISSION",
    "HELD_FOR_REVIEW",
    "NEEDS_REVIEW",
}

SECRETS = [
    v for v in (os.environ.get(n) for n in ("CALENDLY_ADMIN_TOKEN", "CALENDLY_USER_TOKEN")) if v
]
summary: list[tuple[str, str, str]] = []


class StepFailed(Exception):
    pass


def say(text: str = "") -> None:
    for secret in SECRETS:
        text = text.replace(secret, "[REDACTED]")
    print(text, flush=True)


def record(step: str, ok: bool, note: str = "") -> None:
    summary.append((step, "PASS" if ok else "FAIL", note))
    say(f"  [{'PASS' if ok else 'FAIL'}] {step}" + (f": {note}" if note else ""))


class Api:
    def __init__(self) -> None:
        # Calls wait while the server works on the job, so the timeout is generous.
        self.http = httpx.Client(base_url=BASE, timeout=600.0)
        self.slowest_poll = 0.0

    def call(self, method: str, path: str, expect: int = 200, **kwargs) -> dict:
        resp = self.http.request(method, path, **kwargs)
        if resp.status_code != expect:
            raise StepFailed(f"{method} {path} returned {resp.status_code}: {resp.text[:600]}")
        return resp.json()


class Steps:
    """Prints each step label once it has finished, plus the one now running."""

    def __init__(self, job_id: str) -> None:
        self.job_id, self.seen = job_id, set()

    def show(self, job: dict) -> None:
        for step in job["steps"]:
            key = (step["seq"], step["status"])
            if key not in self.seen:
                self.seen.add(key)
                say(f"    step {step['seq']}: {step['label']} ({step['status']})")


def poll(api: Api, job_id: str, steps: Steps, until: set[str]) -> dict:
    deadline = time.time() + 900
    while True:
        started = time.time()
        job = api.call("GET", f"/jobs/{job_id}")
        api.slowest_poll = max(api.slowest_poll, time.time() - started)
        steps.show(job)
        if job["state"] in until:
            return job
        if time.time() > deadline:
            raise StepFailed(f"still {job['state']} after 15 minutes")
        time.sleep(2)


def reason_for(api: Api, job_id: str, job: dict) -> str:
    """Why a job stopped: its plain message, plus the trace or the last vendor requests."""
    text = f"state {job['state']}: {job['message']}"
    trace = api.http.get(f"/jobs/{job_id}/trace")
    if trace.status_code == 200:
        body = trace.json()
        text += f" | reason={body.get('reason')} failure={json.dumps(body.get('failure'))[:600]}"
    else:
        detail = api.call("GET", f"/jobs/{job_id}/detail")
        bad = [q["technical"] for q in detail["requests"] if q["technical"]["status"] >= 400]
        if bad:
            text += f" | refused requests: {bad}"
    return text


def start(api: Api, label: str, token_env: str, expected_role: str) -> tuple[str, Steps, dict]:
    """Steps 1–4: create, token, connection test, plan."""
    token = os.environ.get(token_env)
    if not token:
        record(f"{label}token", False, f"{token_env} is not set")
        raise StepFailed("no token")

    job_id = api.call("POST", "/jobs", 201, json={"app_name": "calendly"})["id"]
    record(f"{label}1 create job", True, job_id)
    steps = Steps(job_id)

    status = api.call("POST", f"/jobs/{job_id}/token", json={"token": token})["token_status"]
    record(f"{label}2 submit token", status == "connected", status)

    job = poll(api, job_id, steps, STOP_STATES | {"AWAITING_PLAN_APPROVAL"})
    if job["state"] != "AWAITING_PLAN_APPROVAL":
        record(f"{label}build", False, reason_for(api, job_id, job))
        raise StepFailed("build did not reach plan approval")

    conn = api.call("POST", f"/jobs/{job_id}/connection-test", json={})
    steps.show(api.call("GET", f"/jobs/{job_id}"))
    say(f"  token_role: {conn['token_role']}")
    say(f"  message: {conn['message']}")
    record(
        f"{label}3 connection test",
        conn["token_role"] == expected_role,
        f"token_role={conn['token_role']} (expected {expected_role})"
        + ("" if conn["ok"] else f", technical={conn['technical']}"),
    )

    plan = api.call("GET", f"/jobs/{job_id}/plan")
    if plan["notice"]:
        say(f"  {plan['notice']}")
    say(f"  plan: {plan['summary']}")
    for entity in plan["entities"]:
        say(f"    - {entity['label']}: {entity['reads']}")
    for limit in plan["limits"]:
        say(f"    limit: {limit}")
    record(f"{label}4 plan", bool(plan["summary"]))
    return job_id, steps, plan


def admin_flow(api: Api) -> None:
    say("== Admin token ==")
    job_id, steps, plan = start(api, "", "CALENDLY_ADMIN_TOKEN", "admin")
    content_hash = plan["content_hash"]

    out = api.call(
        "POST",
        f"/jobs/{job_id}/approvals/plan",
        json={"decision": "approve", "content_hash": content_hash},
    )
    record("5 approve plan", out["job_state"] == "TESTING", out["job_state"])

    job = poll(api, job_id, steps, STOP_STATES)
    if job["state"] != "AWAITING_RESULTS_APPROVAL":
        record("6 test run", False, reason_for(api, job_id, job))
        return
    record("6 test run", True, job["state"])

    results = api.call("GET", f"/jobs/{job_id}/results")
    meta, people = results["run_metadata"], results["people"]
    say(f"  members: {people['members']}")
    say(f"  pending invitations: {people['pending_invitations']}")
    say(f"  coverage: {meta['coverage']}  token_role: {meta['token_role']}")
    say(f"  entity results: {meta['entity_results']}")
    say("  checks: " + ", ".join(f"{c['name']}={c['passed']}" for c in results["checks"]))
    say("  faults:")
    for fault in results["faults"]:
        say(f"    {fault['result']:<9} {fault['label']}: {fault['message']}")
    faults_ok = len(results["faults"]) == 5 and all(
        f["result"] != "failed" for f in results["faults"]
    )
    record(
        "7 results",
        faults_ok and people["members"] is not None,
        f"members={people['members']}, pending={people['pending_invitations']}, "
        f"coverage={meta['coverage']}",
    )

    usage = results["usage"]
    say(f"  usage summary: {usage}")
    record(
        "7 proxy usage metric",
        usage["is_proxy"] is True,
        "exists" if usage["is_proxy"] else f"none: metrics={usage['metrics']}",
    )

    resp = api.http.post(
        f"/jobs/{job_id}/approvals/results",
        json={
            "decision": "approve",
            "content_hash": content_hash,
            "expected_count": {"kind": "exact", "value": 3},
        },
    )
    final = api.call("GET", f"/jobs/{job_id}")
    steps.show(final)
    say(f"  final state: {final['state']}")
    note = final["state"]
    if resp.status_code == 200:
        note += f", count_check={resp.json()['count_check']}"
    else:
        note += f", approval returned {resp.status_code}: {resp.text[:400]}"
    record("8 approve results", final["state"] == "READY", note)


def user_flow(api: Api) -> None:
    say("\n== Regular user token ==")
    start(api, "9.", "CALENDLY_USER_TOKEN", "user")


def search_data() -> None:
    say("\n== Token search in data/ ==")
    files = [p for p in DATA.rglob("*") if p.is_file()]
    if DB.is_file() and DB not in files:
        files.append(DB)
    say(f"  searched {len(files)} files, including the database")
    for name in ("CALENDLY_ADMIN_TOKEN", "CALENDLY_USER_TOKEN"):
        token = os.environ.get(name)
        if not token:
            record(f"10 search {name}", False, "not set, so not searched")
            continue
        hits = [p for p in files if token[:6].encode() in p.read_bytes()]
        full = [p for p in hits if token.encode() in p.read_bytes()]
        say(f"  {name} (first 6 characters): {'FOUND' if hits else 'NOT FOUND'}")
        for p in hits[:10]:
            say(f"    in {p.relative_to(ROOT)}" + (" (FULL token)" if p in full else ""))
        record(
            f"10 search {name}",
            not hits,
            "NOT FOUND" if not hits else f"FOUND in {len(hits)} files, full token in {len(full)}",
        )


def main() -> int:
    api = Api()
    for flow in (admin_flow, user_flow):
        try:
            flow(api)
        except (StepFailed, httpx.HTTPError, OSError, KeyError, ValueError) as e:
            record(f"{flow.__name__} stopped", False, f"{type(e).__name__}: {e}")
    search_data()
    say("\n== Summary ==")
    for step, verdict, note in summary:
        say(f"{verdict}  {step}" + (f" — {note}" if note else ""))
    say(f"slowest status poll: {api.slowest_poll:.1f} s")
    return 0 if all(v == "PASS" for _, v, _ in summary) else 1


if __name__ == "__main__":
    sys.exit(main())
