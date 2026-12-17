"""Live accuracy eval on Calendly. Records Gemini's response under evals/.

Reports field accuracy; it does not assert a threshold (that is test_extract.py).
"""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from builder import extract as ex
from builder.profile import SCHEMA_PATH
from model.providers.fake import FakeProvider, prompt_hash

from .scoring import UNSCORED_SECTIONS, score

EVALS = Path(__file__).resolve().parents[2] / "evals"
EVAL_RESPONSES = EVALS / "model_responses"


def _write_report(report):
    EVALS.mkdir(exist_ok=True)
    (EVALS / "accuracy.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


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
def test_gemini_extract_and_record(
    calendly_shapes, calendly_index, expected_profile, monkeypatch, capsys
):
    """The accuracy eval: writes evals/accuracy.json whether the model call works or not."""
    if not os.environ.get("GEMINI_API_KEY"):
        pytest.skip("GEMINI_API_KEY not set")
    monkeypatch.setenv("MODEL_PROVIDER", "gemini")
    monkeypatch.delenv("FALLBACK_PROVIDER", raising=False)  # never record another model's answer
    prompt, schema = ex.build_prompt(calendly_shapes), json.loads(SCHEMA_PATH.read_text())
    report = {
        "run_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "provider": "gemini",
        "model": os.environ.get("MODEL_NAME"),
        "prompt_hash": prompt_hash(prompt, schema),
        "unscored": list(UNSCORED_SECTIONS),
    }
    try:
        result = ex.extract(calendly_shapes, calendly_index)
    except ex.ExtractionError as e:
        _write_report({**report, "status": "failed", "error": str(e), "field_accuracy": None})
        raise
    share, wrong, extra = score(expected_profile, result.profile)
    _write_report(
        {
            **report,
            "status": "ok",
            "field_accuracy": round(share, 4),
            "verified": result.verification.verified,
            "wrong": {k: {"expected": w, "got": g} for k, (w, g) in wrong.items()},
            "extra": extra,
        }
    )
    FakeProvider(EVAL_RESPONSES).save(
        prompt, schema, result.profile, result.usage.input_tokens, result.usage.output_tokens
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
