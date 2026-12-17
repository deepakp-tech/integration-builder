"""One structured-output model call: redacted shapes in, a connector profile out (FR2).

The output is validated and never repaired: anything invalid fails the job with the error.
"""

import json
import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import jsonschema

from builder.profile import SCHEMA_PATH, validate_profile
from builder.spec_index import SpecIndex
from builder.verify import VerificationResult, verify
from model.adapter import ProviderError, SchemaInvalidOutput, Usage, complete_structured

log = logging.getLogger("builder.extract")

TEMPLATE = Path(__file__).with_name("prompts") / "extract.md"
MAX_PROMPT_TOKENS = 40_000


class ExtractionError(Exception):
    """The job fails: the prompt was too large, the call failed or the output was invalid."""


@dataclass
class Extraction:
    profile: dict[str, Any]
    usage: Usage
    verification: VerificationResult | None = None  # beside the profile, never inside it


def _compact(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"))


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


def extract(shapes: dict[str, Any], index: SpecIndex | None = None) -> Extraction:
    """Extract a profile; with the spec ``index``, also verify it against the spec."""
    prompt = build_prompt(shapes)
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
    verification = verify(profile, index) if index else None
    return Extraction(profile, usage, verification)
