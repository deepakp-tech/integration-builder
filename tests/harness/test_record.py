"""Record helpers: personal data is replaced consistently; page size is forced for paging steps."""

from harness.record import ALIAS_ID, Pseudonymizer, describe_reset, with_page_size
from tests.harness.conftest import calendly_profile


def test_emails_are_replaced_consistently_everywhere():
    p = Pseudonymizer()
    a = p({"user": {"email": "Ada@Corp.io"}, "note": "cc ada@corp.io and bob@corp.io"})
    b = p({"invitee": "ADA@CORP.IO"})
    alias = a["user"]["email"]
    assert alias.endswith("@example.com") and "ada" not in alias.lower()
    assert a["note"].startswith(f"cc {alias} and ")
    assert "bob@corp.io" not in a["note"]
    assert b["invitee"] == alias  # same person, same alias, case ignored


def test_names_and_personal_urls_are_replaced_but_ids_kept():
    p = Pseudonymizer()
    body = {
        "resource": {
            "uri": "https://api.calendly.com/users/AAA",
            "name": "Ada Lovelace",
            "slug": "ada-lovelace",
            "scheduling_url": "https://calendly.com/ada-lovelace",
            "avatar_url": "https://cdn/ada.png",
            "role": "owner",
            "created_at": "2026-01-01T00:00:00Z",
        }
    }
    out = p(body)["resource"]
    assert out["uri"] == "https://api.calendly.com/users/AAA"
    assert out["role"] == "owner" and out["created_at"] == "2026-01-01T00:00:00Z"
    for key in ("name", "slug", "scheduling_url", "avatar_url"):
        assert "ada" not in str(out[key]).lower()
    assert p({"name": "Ada Lovelace"})["name"] == out["name"]


def test_aliases_differ_between_recordings():
    assert Pseudonymizer()({"e": "a@b.io"}) != Pseudonymizer()({"e": "a@b.io"})


def test_with_page_size_sets_the_page_size_on_paging_steps_only():
    p = with_page_size(calendly_profile())
    by_id = {s["id"]: s for s in p["steps"]}
    assert by_id["members"]["params"]["count"] == 1
    assert by_id["scheduled_events"]["params"]["count"] == 1
    assert "count" not in by_id["current_user"]["params"]
    assert "count" not in calendly_profile()["steps"][1]["params"]  # input untouched


def test_describe_reset_names_the_format():
    assert describe_reset("X-RateLimit-Reset", "42")["format"] == "seconds_until_reset"
    assert describe_reset("X-RateLimit-Reset", "1797465600")["format"] == "epoch_seconds"
    assert describe_reset("X-RateLimit-Reset", "Tue, 01 Dec 2026 00:00:00 GMT")["format"] == (
        "unrecognized"
    )
    assert describe_reset("X-RateLimit-Reset", None)["format"] == "absent"


UUID_A = "1f0e2d3c-4b5a-4968-8776-655443322110"
UUID_B = "9b2e1f00-1234-4abc-8def-0123456789ab"


def test_ids_are_aliased_consistently_including_uris_and_queries():
    p = Pseudonymizer()
    body = {
        "uri": f"https://api.calendly.com/users/{UUID_B}",
        "organization": f"https://api.calendly.com/organizations/{UUID_A.upper()}",
        "next_page": (
            "https://api.calendly.com/organization_memberships?organization="
            f"https%3A%2F%2Fapi.calendly.com%2Forganizations%2F{UUID_A}&page_token=X"
        ),
    }
    out = p(body)
    text = str(out).lower()
    assert UUID_A not in text and UUID_B not in text
    alias_a = p.id(UUID_A)
    assert ALIAS_ID.fullmatch(alias_a) and alias_a != UUID_A
    assert out["organization"].endswith(f"/organizations/{alias_a}")
    assert f"%2Forganizations%2F{alias_a}&" in out["next_page"]
    assert p(f"/organizations/{UUID_A}/invitations") == f"/organizations/{alias_a}/invitations"
    assert p(alias_a) == alias_a  # aliasing is idempotent


def test_pseudonymizer_reports_hashes_of_the_real_ids_it_replaced():
    import hashlib

    p = Pseudonymizer()
    p({"a": UUID_A, "b": f"x/{UUID_B}"})
    assert p.real_id_hashes() == sorted(
        hashlib.sha256(u.encode()).hexdigest() for u in (UUID_A, UUID_B)
    )
