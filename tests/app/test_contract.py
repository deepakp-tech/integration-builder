"""Implemented routes match docs/api.md; documented routes not built yet say so in the doc."""

import re
from pathlib import Path

from fastapi.routing import APIRoute

from app.api import create_app

DOC = (Path(__file__).resolve().parents[2] / "docs" / "api.md").read_text()
DEFERRED_MARK = "Not in the MVP"


def documented() -> dict[tuple[str, str], str]:
    out = {}
    heads = list(re.finditer(r"^### `(GET|POST) (/[^`]*)`\s*$", DOC, re.M))
    for i, m in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(DOC)
        out[(m.group(1), m.group(2))] = DOC[m.end() : end]
    return out


def implemented(orch) -> set[tuple[str, str]]:
    routes = set()
    for r in create_app(orch).routes:
        if isinstance(r, APIRoute):
            path = r.path.removeprefix("/api").replace("{job_id}", "{id}")
            for method in r.methods:
                routes.add((method, path))
    return routes


def test_every_implemented_route_is_documented(orch):
    assert implemented(orch) <= set(documented())


def test_every_documented_route_is_implemented_or_marked_deferred(orch):
    built = implemented(orch)
    for route, section in documented().items():
        assert route in built or DEFERRED_MARK in section, route


def test_job_states_in_the_doc_match_the_state_machine():
    from app.states import JobState

    line = re.search(r"Build job \(`job.state`\): (.+?)\n\n", DOC, re.S).group(1)
    assert set(re.findall(r"`([A-Z_]+)`", line)) == {s.value for s in JobState}
