"""T04 criterion 5 on the saved copy of Calendly's spec."""

from pathlib import Path

import pytest

from builder.retrieve import RetrievalError, retrieve
from builder.spec_index import SpecIndex, parse

SPEC_FILE = Path(__file__).resolve().parents[1] / "fixtures" / "calendly_openapi.json"


@pytest.fixture(scope="module")
def index():
    return SpecIndex(parse(SPEC_FILE.read_bytes()))


def test_calendly_operations(index):
    got = [(op.method, op.path) for op in retrieve(index).operations]
    assert 3 <= len(got) <= 6
    assert set(got) == {
        ("GET", "/users/me"),
        ("GET", "/organization_memberships"),
        ("GET", "/organizations/{uuid}/invitations"),
        ("GET", "/scheduled_events"),
    }


def test_security_schemes_included(index):
    schemes = retrieve(index).security_schemes
    assert schemes and all(s["scheme"] == "bearer" for s in schemes.values())


def test_referenced_schemas_included_transitively(index):
    r = retrieve(index)
    assert r.schemas
    seen = set()

    def refs(node):
        if isinstance(node, dict):
            if "$ref" in node and node["$ref"].startswith("#/components/schemas/"):
                seen.add(node["$ref"].rsplit("/", 1)[1])
            for v in node.values():
                refs(v)
        elif isinstance(node, list):
            for v in node:
                refs(v)

    refs([op.definition for op in r.operations])
    refs(r.schemas)
    assert seen <= set(r.schemas)


def test_too_few_operations_is_an_error():
    spec = {"openapi": "3.0.0", "paths": {"/things": {"get": {"responses": {}}}}}
    with pytest.raises(RetrievalError):
        retrieve(SpecIndex(spec))


def test_write_methods_never_retrieved():
    spec = {
        "openapi": "3.0.0",
        "paths": {
            "/users/me": {"get": {}},
            "/members": {"get": {}},
            "/invitations": {"post": {}},
            "/events": {"get": {}},
        },
    }
    assert {op.method for op in retrieve(SpecIndex(spec)).operations} == {"GET"}


def test_every_declared_security_scheme_is_kept(index):
    assert set(retrieve(index).security_schemes) == {"oauth2", "personal_access_token"}
