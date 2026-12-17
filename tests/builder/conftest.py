import json
from pathlib import Path

import pytest

from builder.retrieve import retrieve
from builder.shapes import build_shapes
from builder.spec_index import SpecIndex, parse

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
RECORDINGS = FIXTURES / "model_recordings"


@pytest.fixture(scope="session")
def calendly_index():
    return SpecIndex(parse((FIXTURES / "calendly_openapi.json").read_bytes()))


@pytest.fixture(scope="session")
def calendly_shapes(calendly_index):
    return build_shapes(retrieve(calendly_index))


@pytest.fixture
def expected_profile():
    return json.loads((FIXTURES / "calendly_profile.json").read_text())
