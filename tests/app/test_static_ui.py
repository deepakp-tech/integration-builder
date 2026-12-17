"""The built frontend is served at /, with client routes falling back to index.html. /api is
unaffected."""

import pytest
from fastapi.testclient import TestClient

from app.api import create_app


@pytest.fixture
def ui(orch, tmp_path) -> TestClient:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<title>ui-index</title>")
    (dist / "assets" / "app.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("outside")
    return TestClient(create_app(orch, ui_dir=dist))


@pytest.mark.parametrize("path", ["/", "/connect", "/jobs/job_1/plan", "/people/u1", "/dev/states"])
def test_client_routes_get_the_index(ui, path):
    r = ui.get(path)
    assert r.status_code == 200 and "ui-index" in r.text


def test_built_files_are_served(ui):
    r = ui.get("/assets/app.js")
    assert r.status_code == 200 and "console.log" in r.text


def test_a_missing_file_is_not_the_index(ui):
    assert ui.get("/assets/gone.js").status_code == 404


def test_files_outside_the_build_are_not_served(ui):
    for path in ("/%2e%2e/secret.txt", "/assets/%2e%2e/%2e%2e/secret.txt"):
        assert "outside" not in ui.get(path).text


def test_api_is_untouched(ui):
    assert ui.get("/api/jobs").json() == {"jobs": []}
    r = ui.get("/api/nope")
    assert r.status_code == 404 and "ui-index" not in r.text
    assert ui.get("/api/jobs/job_nope").json()["error"]["code"] == "not_found"
    assert ui.delete("/api/jobs").status_code == 405


def test_only_reads_reach_the_ui(ui):
    assert ui.post("/connect").status_code == 404


def test_without_a_build_the_api_still_works(orch, tmp_path):
    api = TestClient(create_app(orch, ui_dir=tmp_path / "nothing"))
    assert api.get("/api/jobs").status_code == 200
    assert api.get("/").status_code == 404
