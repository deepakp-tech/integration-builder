"""Structured-output model calls: redacted shapes in, a connector profile out (FR2, FR9).

``extract`` is one call. If its profile fails verification, ``repair`` makes one more call with the
failed checks, and only what those checks name may change. Invalid output is never patched up.
"""

import copy
import json
import logging
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import jsonschema

from builder.profile import SCHEMA_PATH, validate_profile
from builder.repair import constrain
from builder.spec_index import SpecIndex
from builder.verify import Check, VerificationResult, verify
from model.adapter import ProviderError, SchemaInvalidOutput, Usage, complete_structured

log = logging.getLogger("builder.extract")

TEMPLATE = Path(__file__).with_name("prompts") / "extract.md"
REPAIR_TEMPLATE = TEMPLATE.with_name("repair.md")
MAX_PROMPT_TOKENS = 40_000


class ExtractionError(Exception):
    """The job fails: the prompt was too large, the call failed or the output was invalid."""


@dataclass
class Extraction:
    profile: dict[str, Any]
    usage: Usage
    verification: VerificationResult | None = None  # beside the profile, never inside it
    rejected: list[str] = field(default_factory=list)  # repair changes outside the failed checks


def _compact(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"))


def _canonical(value: Any) -> str:
    """Key order independent, so the same profile always gives the same prompt."""
    return json.dumps(value, separators=(",", ":"), sort_keys=True)


def build_prompt(shapes: dict[str, Any]) -> str:
    schema = json.loads(SCHEMA_PATH.read_text())
    return (
        TEMPLATE.read_text()
        .replace("{{SCHEMA}}", _compact(schema))
        .replace("{{SHAPES}}", _compact(shapes))
    )


def estimate_tokens(text: str) -> int:
    """Deliberately high estimate (3 characters a token); no tokenizer dependency."""
    return math.ceil(len(text) / 3)


def _call(prompt: str) -> tuple[dict[str, Any], Usage]:
    estimated = estimate_tokens(prompt)
    log.info(_compact({"event": "extract_prompt", "estimated_tokens": estimated}))
    if estimated > MAX_PROMPT_TOKENS:
        raise ExtractionError(f"prompt is about {estimated} tokens; limit {MAX_PROMPT_TOKENS}")
    try:
        profile, usage = complete_structured(prompt, json.loads(SCHEMA_PATH.read_text()))
        validate_profile(profile)
    except (SchemaInvalidOutput, ProviderError) as e:
        raise ExtractionError(f"{type(e).__name__}: {e}") from e
    except jsonschema.ValidationError as e:
        raise ExtractionError(f"invalid profile: {e.message}") from e
    log.info(_compact({"event": "extract_done", "input_tokens": usage.input_tokens}))
    return profile, usage


def extract(shapes: dict[str, Any], index: SpecIndex | None = None) -> Extraction:
    """Extract a profile; with the spec ``index``, also verify it against the spec."""
    profile, usage = _call(build_prompt(shapes))
    verification = verify(profile, index) if index else None
    return Extraction(profile, usage, verification)


def build_repair_prompt(
    shapes: dict[str, Any], profile: dict[str, Any], failed: list[Check]
) -> str:
    """Shapes (redacted), the profile and the failed checks: no record values."""
    checks = [{k: v for k, v in asdict(c).items() if v is not None and k != "ok"} for c in failed]
    return (
        REPAIR_TEMPLATE.read_text()
        .replace("{{SCHEMA}}", _compact(json.loads(SCHEMA_PATH.read_text())))
        .replace("{{SHAPES}}", _compact(shapes))
        .replace("{{PROFILE}}", _canonical(profile))
        .replace("{{CHECKS}}", _canonical(checks))
    )


def repair(
    shapes: dict[str, Any], profile: dict[str, Any], failed: list[Check], index: SpecIndex
) -> Extraction:
    """One repair call. A change outside the failed checks rejects the whole repair."""
    answer, usage = _call(build_repair_prompt(shapes, profile, failed))
    merged, rejected = constrain(copy.deepcopy(profile), answer, failed)
    return Extraction(merged, usage, verify(merged, index), rejected)
