"""Escalation-path backup: save a hand-corrected profile as an approved, reusable connector.

Run from the repo root with the same environment as the server:

    set -a; . ./.env; set +a; python scripts/seed_connector.py

The profile is checked against the app's current API description, rendered, hashed and stored as
an approved READY connector with source "engineer-corrected". The next build of that app, on the
same API description, reuses it without calling the model. Running it is the engineer's approval
of the profile; each later job still needs both of its own approvals. No token is used and nothing
is sent to the app's API.
"""

import argparse
import json
import os
import sqlite3
import sys
import uuid
from pathlib import Path

import httpx
import jsonschema

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from app.approvals import record_approval  # noqa: E402
from app.orchestrator import CONNECTOR_VERSION, SEEDED  # noqa: E402
from app.states import JobState  # noqa: E402
from app.store import connect, init_db  # noqa: E402
from builder.discover import NeedsSpec, discover  # noqa: E402
from builder.profile import validate_profile  # noqa: E402
from builder.render import render  # noqa: E402
from builder.spec_index import SpecIndex  # noqa: E402
from builder.verify import verify  # noqa: E402

SOURCE = "engineer-corrected"
DEFAULT_PROFILE = ROOT / "tests" / "fixtures" / "calendly_profile.json"
SCHEMA = ROOT / "builder" / "profile_schema.json"


class SeedError(Exception):
    pass


def seed(
    conn: sqlite3.Connection,
    data_dir: Path,
    docs_client: httpx.Client,
    profile_path: Path = DEFAULT_PROFILE,
    app_name: str = "Calendly",
) -> str:
    """Store the connector and return the id of the job record that holds it."""
    profile = json.loads(profile_path.read_text())
    try:
        jsonschema.validate(profile, json.loads(SCHEMA.read_text()))
        validate_profile(profile)
    except (jsonschema.ValidationError, ValueError) as e:
        raise SeedError(f"The profile is not valid: {getattr(e, 'message', e)}") from None
    try:
        found = discover(app_name, docs_client)
    except httpx.HTTPError as e:
        raise SeedError(f"Couldn't fetch {app_name}'s API description: {e}") from None
    if isinstance(found, NeedsSpec):
        raise SeedError(f"No API description found for {app_name}.")
    checked = verify(profile, SpecIndex(found.spec))
    if not checked.verified:
        failed = ", ".join(sorted({c.target for c in checked.checks if not c.ok}))
        raise SeedError(f"The profile doesn't match the API description: {failed}")

    rendered = render(profile)
    content_hash = "sha256:" + rendered.hash
    app_id = app_name.lower()
    row = conn.execute(
        "SELECT c.job_id FROM connectors c JOIN jobs j ON j.id = c.job_id WHERE c.app_id = ?"
        " AND c.spec_hash = ? AND c.content_hash = ? AND c.source = ? AND j.sample = 0",
        (app_id, found.sha256, content_hash, SOURCE),
    ).fetchone()
    if row:
        return row["job_id"]

    job_id = "job_" + uuid.uuid4().hex[:12]
    job_dir = data_dir / "jobs" / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "connector.py").write_text(rendered.code)
    config = json.dumps(profile)
    with conn:
        conn.execute(
            "INSERT INTO jobs (id, app_name, state, state_reason, message, next_step,"
            " config_json, code, content_hash, spec_hash, source)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                job_id,
                app_name,
                JobState.READY.value,
                SEEDED,
                f"An engineer-corrected {app_name} connector is ready to reuse.",
                "None needed.",
                config,
                rendered.code,
                content_hash,
                found.sha256,
                SOURCE,
            ),
        )
        conn.execute(
            "INSERT INTO connectors (job_id, app_id, version, config_json, code_path,"
            " content_hash, spec_hash, source) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                job_id,
                app_id,
                f"{CONNECTOR_VERSION}-{job_id}",
                config,
                str(job_dir / "connector.py"),
                content_hash,
                found.sha256,
                SOURCE,
            ),
        )
    for kind in ("plan", "results"):
        record_approval(conn, job_id, kind, content_hash, acknowledgment=f"seeded: {SOURCE}")
    return job_id


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    args = parser.parse_args()
    data_dir = Path(os.environ.get("DATA_DIR", "./data"))
    conn = connect(os.environ.get("DATABASE_URL") or f"sqlite:///{data_dir / 'app.db'}")
    init_db(conn)
    try:
        job_id = seed(conn, data_dir, httpx.Client(timeout=20.0), args.profile)
    except SeedError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"Saved. Technical details: http://localhost:8000/jobs/{job_id}/detail")
    print("The next Calendly build will reuse this connector without calling the model.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
