"""T04 criterion 6: names, types and spec examples only; recorded values never appear."""

import json
from pathlib import Path

from builder.retrieve import retrieve
from builder.shapes import build_shapes
from builder.spec_index import SpecIndex, parse

FIX = Path(__file__).resolve().parents[1] / "fixtures"
CANARY = "CANARY-7f3a9c-do-not-leak"


def _spec():
    user = {
        "type": "object",
        "description": CANARY,
        "required": ["email"],
        "properties": {
            "email": {"type": "string", "format": "email", "example": "a@example.com"},
            "role": {"type": "string", "enum": ["owner", "user"], "default": CANARY},
            "note": {"type": ["string", "null"], "x-recorded": CANARY},
            "parent": {"$ref": "#/components/schemas/User"},
        },
    }
    body = {
        "200": {
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "collection": {
                                "type": "array",
                                "items": {"$ref": "#/components/schemas/User"},
                            }
                        },
                    },
                    "example": {"collection": [{"email": CANARY}]},
                }
            }
        }
    }
    op = {
        "description": CANARY,
        "summary": CANARY,
        "responses": body,
        "parameters": [
            {"name": "count", "in": "query", "schema": {"type": "integer"}, "description": CANARY}
        ],
    }
    return {
        "openapi": "3.1.0",
        "paths": {"/users/me": {"get": op}, "/members": {"get": op}, "/events": {"get": op}},
        "components": {
            "schemas": {"User": user},
            "securitySchemes": {"t": {"type": "http", "scheme": "bearer", "description": CANARY}},
        },
    }


def shapes(spec):
    return build_shapes(retrieve(SpecIndex(spec)))


def test_names_types_and_examples_kept():
    s = shapes(_spec())
    op = next(o for o in s["operations"] if o["path"] == "/members")
    item = op["response"]["collection"][0]
    assert "string" in item["email"] and "a@example.com" in item["email"]
    assert "owner" in item["role"] and "string" in item["role"]
    assert "null" in item["note"]
    assert op["parameters"][0] == {"name": "count", "in": "query", "type": "integer"}
    assert s["security_schemes"] == {"t": {"type": "http", "scheme": "bearer"}}


def test_canary_in_free_text_defaults_and_body_examples_never_appears():
    assert CANARY not in json.dumps(shapes(_spec()))


def test_canary_seeded_in_a_recording_never_appears(tmp_path):
    recording = json.loads((FIX / "calendly" / "memberships_p1.json").read_text())
    recording["collection"][0]["user"]["name"] = CANARY
    (tmp_path / "rec.json").write_text(json.dumps(recording))
    spec = parse((FIX / "calendly_openapi.json").read_bytes())
    assert CANARY not in json.dumps(shapes(spec))


def test_token_like_example_is_scrubbed():
    spec = _spec()
    spec["components"]["schemas"]["User"]["properties"]["email"]["example"] = "Bearer abcdef123456"
    assert "abcdef123456" not in json.dumps(shapes(spec))
