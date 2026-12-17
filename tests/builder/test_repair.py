"""One repair attempt: it may change only what the failed checks name."""

import copy
import json

import pytest

from builder import extract as ex
from builder.profile import SCHEMA_PATH
from builder.verify import verify
from model.providers.fake import FakeProvider

SCHEMA = json.loads(SCHEMA_PATH.read_text())


def _row(p, step, target):
    return next(r for r in p["mappings"]["User"] if r["step"] == step and r["target"] == target)


@pytest.fixture
def fake(monkeypatch, tmp_path):
    monkeypatch.setenv("MODEL_PROVIDER", "fake")
    monkeypatch.setenv("MODEL_NAME", "fake")
    monkeypatch.setenv("FAKE_RECORDINGS_DIR", str(tmp_path))
    monkeypatch.delenv("FALLBACK_PROVIDER", raising=False)
    return FakeProvider(tmp_path)


@pytest.fixture
def broken(expected_profile):
    p = copy.deepcopy(expected_profile)
    _row(p, "invitations", "source_user_id")["source"] = "$.user"
    return p


def run(fake, shapes, index, broken, answer):
    failed = [c for c in verify(broken, index).checks if not c.ok]
    prompt = ex.build_repair_prompt(shapes, broken, failed)
    fake.save(prompt, SCHEMA, answer, 10, 5)
    return prompt, ex.repair(shapes, broken, failed, index)


def test_repair_prompt_holds_shapes_profile_and_failed_checks(
    calendly_shapes, calendly_index, broken
):
    failed = [c for c in verify(broken, calendly_index).checks if not c.ok]
    prompt = ex.build_repair_prompt(calendly_shapes, broken, failed)
    assert json.dumps(calendly_shapes, separators=(",", ":")) in prompt
    assert json.dumps(broken, separators=(",", ":"), sort_keys=True) in prompt
    assert "$.user" in prompt and failed[0].detail in prompt


def test_a_repair_of_the_named_mapping_verifies(
    fake, calendly_shapes, calendly_index, broken, expected_profile
):
    _, out = run(fake, calendly_shapes, calendly_index, broken, expected_profile)
    assert out.rejected == [] and out.verification.verified
    assert out.profile == expected_profile
    assert out.usage.input_tokens == 10


def test_reworded_reasons_are_ignored_not_applied(
    fake, calendly_shapes, calendly_index, broken, expected_profile
):
    answer = copy.deepcopy(expected_profile)
    _row(answer, "members", "email")["reason"] = "Different words."
    _, out = run(fake, calendly_shapes, calendly_index, broken, answer)
    assert out.rejected == [] and out.profile == expected_profile


@pytest.mark.parametrize(
    "change",
    [
        lambda p: _row(p, "members", "email").__setitem__("source", "$.user.name"),
        lambda p: p["steps"][1]["params"].__setitem__("email", "x"),
        lambda p: p["steps"].insert(1, p["steps"].pop(2)),  # reorder
        lambda p: p.__setitem__("base_url", "https://api.example.com"),
        lambda p: p["mappings"]["User"].remove(_row(p, "invitations", "source_user_id")),
    ],
)
def test_other_changes_are_rejected(
    change, fake, calendly_shapes, calendly_index, broken, expected_profile
):
    answer = copy.deepcopy(expected_profile)
    change(answer)
    _, out = run(fake, calendly_shapes, calendly_index, broken, answer)
    assert out.rejected and out.profile == broken and not out.verification.verified


def test_prompts_carry_the_general_rules_without_vendor_words(calendly_shapes):
    for text in (ex.TEMPLATE.read_text(), ex.REPAIR_TEMPLATE.read_text()):
        for word in ("calendly", "organization_memberships", "scheduled_events", "invitations"):
            assert word not in text.lower()
    rules = ex.TEMPLATE.read_text().lower()
    assert "without an account" in rules and "only pending" in rules
    assert "every role value" in rules and "admin-type" in rules
