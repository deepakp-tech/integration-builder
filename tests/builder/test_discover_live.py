"""T04 criterion 2 against Calendly's real docs site. Writes the offline copy of the spec."""

from pathlib import Path

import httpx
import pytest

from builder.discover import Found, discover

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "calendly_openapi.json"


@pytest.mark.live
def test_calendly_spec_discovered(capsys):
    with httpx.Client(timeout=30) as client:
        result = discover("Calendly", client)
    assert isinstance(result, Found), result
    assert "/organization_memberships" in result.spec["paths"]
    FIXTURE.write_bytes(result.raw)
    with capsys.disabled():
        print(f"\nCalendly spec URL: {result.url}\nsha256: {result.sha256}")
        print("tried:", *result.tried, sep="\n  ")
