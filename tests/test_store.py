import sqlite3

import pytest

from app.store import TABLES, connect, init_db

SECRET_NAMES = {"token", "api_key", "secret", "authorization", "password", "bearer"}
REQUIRED = {"jobs", "steps", "recordings", "connectors", "approvals"}


def _tables(conn):
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    return {r[0] for r in rows}


def test_creates_required_tables(tmp_path):
    conn = connect(f"sqlite:///{tmp_path / 'app.db'}")
    init_db(conn)
    assert REQUIRED <= _tables(conn)
    assert REQUIRED == set(TABLES)


def test_init_is_idempotent(tmp_path):
    url = f"sqlite:///{tmp_path / 'app.db'}"
    conn = connect(url)
    init_db(conn)
    conn.execute("INSERT INTO jobs (id, app_name, state) VALUES ('j1', 'calendly', 'INGESTING')")
    conn.commit()
    init_db(conn)
    init_db(connect(url))
    assert conn.execute("SELECT count(*) FROM jobs").fetchone()[0] == 1
    assert REQUIRED <= _tables(conn)


def test_plain_path_accepted(tmp_path):
    conn = connect(tmp_path / "x.db")
    init_db(conn)
    assert REQUIRED <= _tables(conn)


def test_non_sqlite_url_rejected():
    with pytest.raises(ValueError):
        connect("postgres://h/db")


def test_no_secret_columns(tmp_path):
    conn = connect(tmp_path / "x.db")
    init_db(conn)
    for t in REQUIRED:
        cols = [r[1].lower() for r in conn.execute(f"PRAGMA table_info({t})")]
        for c in cols:
            assert c not in SECRET_NAMES and not c.endswith(("_token", "_secret", "_key")), (t, c)


def test_foreign_keys_enforced(tmp_path):
    conn = connect(tmp_path / "x.db")
    init_db(conn)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO steps (job_id, seq, name, status) VALUES ('missing', 1, 'x', 'ok')"
        )


def test_an_older_database_gains_the_new_columns(tmp_path):
    conn = connect(tmp_path / "old.db")
    with conn:
        conn.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY, app_name TEXT NOT NULL)")
    init_db(conn)
    columns = {r[1] for r in conn.execute("PRAGMA table_info(jobs)")}
    assert {"spec_hash", "state", "results_json"} <= columns
