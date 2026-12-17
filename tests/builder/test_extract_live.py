"""Live extraction on Calendly. Gemini's response is recorded for the fake provider.

Reports field accuracy; it does not assert a threshold (that is test_extract.py).
"""

import json
import os

import pytest

from builder import extract as ex
from builder.profile import SCHEMA_PATH
from model.providers.fake import FakeProvider

from .conftest import RECORDINGS
from .scoring import score


def _report(capsys, result, expected):
    share, wrong, extra = score(expected, result.profile)
    usage = result.usage
    with capsys.disabled():
        print(f"\n{usage.provider}/{usage.model} fallback={usage.fallback_used}")
        print(f"tokens in={usage.input_tokens} out={usage.output_tokens} ms={usage.latency_ms}")
        print(f"field accuracy {share:.1%}; {len(wrong)} wrong, {len(extra)} extra")
        for key, (want, got) in wrong.items():
            print(f"  {key}: expected {want} got {got}")
        print("  extra:", extra)


@pytest.mark.live
def test_gemini_extract_and_record(calendly_shapes, expected_profile, monkeypatch, capsys):
    if not os.environ.get("GEMINI_API_KEY"):
        pytest.skip("GEMINI_API_KEY not set")
    monkeypatch.setenv("MODEL_PROVIDER", "gemini")
    monkeypatch.delenv("FALLBACK_PROVIDER", raising=False)  # never record another model's answer
    result = ex.extract(calendly_shapes)
    FakeProvider(RECORDINGS).save(
        ex.build_prompt(calendly_shapes),
        json.loads(SCHEMA_PATH.read_text()),
        result.profile,
        result.usage.input_tokens,
        result.usage.output_tokens,
    )
    _report(capsys, result, expected_profile)


@pytest.mark.live
def test_groq_extract_for_comparison(calendly_shapes, expected_profile, monkeypatch, capsys):
    if not os.environ.get("GROQ_API_KEY"):
        pytest.skip("GROQ_API_KEY not set")
    monkeypatch.setenv("MODEL_PROVIDER", "groq")
    monkeypatch.setenv("MODEL_NAME", "openai/gpt-oss-120b")
    monkeypatch.delenv("FALLBACK_PROVIDER", raising=False)
    _report(capsys, ex.extract(calendly_shapes), expected_profile)
