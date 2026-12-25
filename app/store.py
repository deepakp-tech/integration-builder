"""SQLite store. Holds no tokens or secrets (hard rule 2): there is no column for them."""

import sqlite3
from pathlib import Path

TABLES: dict[str, str] = {
    "jobs": """
        CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY,
            tenant_id TEXT NOT NULL DEFAULT '',
            app_name TEXT NOT NULL,
            docs_url TEXT,
            state TEXT NOT NULL,
            state_reason TEXT,
            message TEXT,
            next_step TEXT,
            token_status TEXT NOT NULL DEFAULT 'missing',
            token_role TEXT,
            config_json TEXT,
            code TEXT,
            content_hash TEXT,
            spec_hash TEXT,
            results_json TEXT,
            reads_json TEXT,
            faults_json TEXT,
            failure_json TEXT,
            source TEXT,
            sample INTEGER NOT NULL DEFAULT 0,
            model_input_tokens INTEGER NOT NULL DEFAULT 0,
            model_output_tokens INTEGER NOT NULL DEFAULT 0,
            cost_usd REAL NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        )""",
    "steps": """
        CREATE TABLE IF NOT EXISTS steps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            seq INTEGER NOT NULL,
            name TEXT NOT NULL,
            status TEXT NOT NULL,
            detail_json TEXT,
            started_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            ended_at TEXT,
            UNIQUE (job_id, seq)
        )""",
    "recordings": """
        CREATE TABLE IF NOT EXISTS recordings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            path TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            request_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        )""",
    "connectors": """
        CREATE TABLE IF NOT EXISTS connectors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            app_id TEXT NOT NULL,
            version TEXT NOT NULL,
            config_json TEXT NOT NULL,
            code_path TEXT,
            content_hash TEXT NOT NULL,
            spec_hash TEXT,
            source TEXT,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            UNIQUE (app_id, version)
        )""",
    "approvals": """
        CREATE TABLE IF NOT EXISTS approvals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            kind TEXT NOT NULL CHECK (kind IN ('plan', 'results')),
            content_hash TEXT NOT NULL,
            expected_count TEXT,
            acknowledgment TEXT,
            approved_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        )""",
}


def connect(database_url: str | Path) -> sqlite3.Connection:
    """Open SQLite from ``sqlite:///path`` (or a plain path) with foreign keys on."""
    url = str(database_url)
    if "://" in url:
        if not url.startswith("sqlite:///"):
            raise ValueError("only sqlite:/// URLs are supported")
        url = url.removeprefix("sqlite:///")
    if url != ":memory:":
        Path(url).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(url, check_same_thread=False)  # the API serves from a thread pool
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _add_missing_columns(conn: sqlite3.Connection, table: str, ddl: str) -> None:
    """Bring a table from an older database up to date. New NOT NULL columns get no constraint
    unless they have a constant default (SQLite can't add them otherwise)."""
    have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
    for line in ddl.split("(", 1)[1].rsplit(")", 1)[0].split(",\n"):
        words = line.split()
        if not words or words[0] in have or words[0] in ("UNIQUE", "PRIMARY", "FOREIGN"):
            continue
        name, kind = words[0], words[1]
        default = ""
        if "DEFAULT" in words and not words[words.index("DEFAULT") + 1].startswith("("):
            default = f" DEFAULT {words[words.index('DEFAULT') + 1]}"
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}{default}")


def init_db(conn: sqlite3.Connection) -> None:
    """Create all tables, or add columns an older database lacks; safe to run repeatedly."""
    with conn:
        for table, ddl in TABLES.items():
            conn.execute(ddl)
            _add_missing_columns(conn, table, ddl.strip())
