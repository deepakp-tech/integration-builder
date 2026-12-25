"""Structured-output model calls: redacted shapes in, a connector profile out (FR2, FR9).

``extract`` is one call. If its profile fails verification, ``repair`` makes one more call with the
failed checks, and only what those checks name may change. Invalid output is never patched up,
except that a ``source`` with no meaning (``_clean_rows``) is removed before the schema check.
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
from model import adapter
from model.adapter import ProviderError, SchemaInvalidOutput, Usage

log = logging.getLogger("builder.extract")

TEMPLATE = Path(__file__).with_name("prompts") / "extract.md"
REPAIR_TEMPLATE = TEMPLATE.with_name("repair.md")
MAX_PROMPT_TOKENS = 40_000
MAX_SCHEMA_REPAIRS = 2
SYSTEM_FIELDS = frozenset({"tenant_id", "app_id", "raw", "provenance"})


class ExtractionError(Exception):
    """The job fails: the prompt was too large, the call failed or the output was invalid."""


class InvalidPlan(ExtractionError):
    """The answer failed the profile checks and the schema repair couldn't fix it."""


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


def _drop_system_fields(profile: dict[str, Any]) -> None:
    """The app sets whose data this is. A plan never decides that, so such rows are removed before
    the plan is checked, hashed or shown for approval."""
    users = (profile.get("mappings") or {}).get("User")
    if not isinstance(users, list):
        return
    kept = [r for r in users if not (isinstance(r, dict) and r.get("target") in SYSTEM_FIELDS)]
    if len(kept) < len(users):
        log.warning(_compact({"event": "system_fields_dropped", "rows": len(users) - len(kept)}))
        profile["mappings"]["User"] = kept


def _clean_rows(answer: Any) -> None:
    """Remove ``source`` where it means nothing: from a fixed value, and from a count when null."""
    mappings = answer.get("mappings") if isinstance(answer, dict) else None
    cleaned = 0
    for rows in mappings.values() if isinstance(mappings, dict) else []:
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict) or "source" not in row:
                continue
            transform = row.get("transform")
            fixed = isinstance(transform, dict) and "const" in transform
            if fixed or (transform == "count" and row["source"] is None):
                del row["source"]
                cleaned += 1
    if cleaned:
        log.warning(_compact({"event": "mapping_rows_cleaned", "rows": cleaned}))


def complete_structured(prompt: str, json_schema: dict[str, Any]) -> tuple[Any, Usage]:
    return adapter.complete_structured(prompt, json_schema, clean=_clean_rows)


def _call(prompt: str) -> tuple[dict[str, Any], Usage]:
    estimated = estimate_tokens(prompt)
    log.info(_compact({"event": "extract_prompt", "estimated_tokens": estimated}))
    if estimated > MAX_PROMPT_TOKENS:
        raise ExtractionError(f"prompt is about {estimated} tokens; limit {MAX_PROMPT_TOKENS}")
    try:
        profile, usage = complete_structured(prompt, json.loads(SCHEMA_PATH.read_text()))
        _drop_system_fields(profile)
        validate_profile(profile)
    except ProviderError as e:
        raise ExtractionError(f"{type(e).__name__}: {e}") from e
    except SchemaInvalidOutput as e:
        raise InvalidPlan(f"{type(e).__name__}: {e}") from e
    except jsonschema.ValidationError as e:
        raise InvalidPlan(f"invalid profile: {e.message}") from e
    log.info(_compact({"event": "extract_done", "input_tokens": usage.input_tokens}))
    return profile, usage


def _check_from_error(err_msg: str, path: str, output: dict[str, Any]) -> Check | None:
    parts = path.split(".") if path else []
    if len(parts) >= 3 and parts[0] == "mappings" and parts[2].isdigit():
        model, idx = parts[1], int(parts[2])
        rows = output["mappings"].get(model, [])
        if isinstance(rows, list) and idx < len(rows) and isinstance(rows[idx], dict):
            row = rows[idx]
            step = str(row.get("step", ""))
            target = str(row.get("target", ""))
            return Check(
                kind="schema",
                step_id=step,
                target=target,
                ok=False,
                detail=f"{err_msg} (at {path})",
                model=model,
                mapping_step=step,
                field=target,
            )
    if "'capabilities'" in err_msg or (parts and parts[0] == "capabilities"):
        return Check(
            kind="schema",
            step_id="",
            target="capabilities",
            ok=False,
            detail=err_msg,
            part="capabilities",
        )
    if "'pagination'" in err_msg or (parts and parts[0] == "pagination"):
        return Check(
            kind="schema",
            step_id="",
            target="pagination",
            ok=False,
            detail=err_msg,
            part="pagination",
        )
    if len(parts) >= 2 and parts[0] == "steps" and parts[1].isdigit():
        idx = int(parts[1])
        steps = output["steps"]
        if isinstance(steps, list) and idx < len(steps) and isinstance(steps[idx], dict):
            sid = str(steps[idx].get("id", ""))
            return Check(
                kind="schema",
                step_id=sid,
                target=sid,
                ok=False,
                detail=f"{err_msg} (at {path})",
            )
    return None


def _schema_repair_checks(err: SchemaInvalidOutput) -> list[Check]:
    """Targeted Check objects for schema-invalid profiles missing conditional/required fields."""
    if not isinstance(err.output, dict) or "is a required property" not in str(err):
        return []
    if not err.output.get("steps") or not isinstance(err.output.get("mappings"), dict):
        return []
    schema = json.loads(SCHEMA_PATH.read_text())
    validator = jsonschema.validators.validator_for(schema)(schema)
    checks: list[Check] = []
    seen: set[tuple[str | None, str | None, str | None, str | None, str]] = set()
    for val_err in validator.iter_errors(err.output):
        if "is a required property" not in val_err.message:
            continue
        path = ".".join(str(p) for p in val_err.absolute_path)
        check = _check_from_error(val_err.message, path, err.output)
        if check is not None:
            key = (check.model, check.mapping_step, check.field, check.part, check.step_id)
            if key not in seen:
                seen.add(key)
                checks.append(check)
    if checks:
        return checks
    single = _check_from_error(str(err), err.path, err.output)
    return [single] if single is not None else []


def _offending_detail(err: SchemaInvalidOutput) -> str:
    """Summarize the offending location and value/keys without dumping the whole profile."""
    loc = err.path or "<root>"
    node: Any = err.output
    if err.path and isinstance(node, dict):
        for part in err.path.split("."):
            if isinstance(node, dict) and part in node:
                node = node[part]
            elif isinstance(node, list) and part.isdigit() and int(part) < len(node):
                node = node[int(part)]
            else:
                node = None
                break
    if isinstance(node, dict):
        return f"path={loc}, keys={sorted(node.keys())}"
    return f"path={loc}, offending={_compact(node)[:200]}"


def _repair_schema(
    shapes: dict[str, Any], initial_err: SchemaInvalidOutput, index: SpecIndex | None
) -> Extraction:
    schema = json.loads(SCHEMA_PATH.read_text())
    err = initial_err
    for attempt in range(1, MAX_SCHEMA_REPAIRS + 1):
        failed = _schema_repair_checks(err)
        if not failed or not isinstance(err.output, dict):
            raise InvalidPlan(f"SchemaInvalidOutput: {err} ({_offending_detail(err)})") from None
        log.warning(
            _compact(
                {
                    "event": "schema_repair_attempt",
                    "attempt": attempt,
                    "path": err.path or "<root>",
                    "error": str(err),
                }
            )
        )
        repaired: Extraction | None = None
        try:
            repaired = repair(shapes, err.output, failed, None)
            jsonschema.validate(repaired.profile, schema)
            validate_profile(repaired.profile)
            verification = verify(repaired.profile, index) if index else None
            return Extraction(repaired.profile, repaired.usage, verification, repaired.rejected)
        except SchemaInvalidOutput as next_err:
            err = next_err
        except ExtractionError as next_err:
            if isinstance(next_err.__cause__, SchemaInvalidOutput):
                err = next_err.__cause__
            else:
                raise InvalidPlan(
                    f"{next_err}; prior schema error: {err} ({_offending_detail(err)})"
                ) from None
        except jsonschema.ValidationError as val_err:
            path = ".".join(str(p) for p in val_err.absolute_path)
            out = repaired.profile if repaired is not None else err.output
            err = SchemaInvalidOutput(val_err.message, output=out, path=path)
        except ValueError as val_err:
            raise InvalidPlan(
                f"invalid profile after repair: {val_err} ({_offending_detail(err)})"
            ) from None
    raise InvalidPlan(
        f"SchemaInvalidOutput after {MAX_SCHEMA_REPAIRS} repair attempts: {err}"
        f" ({_offending_detail(err)})"
    )


def extract(shapes: dict[str, Any], index: SpecIndex | None = None) -> Extraction:
    """Extract a profile; with the spec ``index``, also verify it against the spec."""
    try:
        profile, usage = _call(build_prompt(shapes))
        verification = verify(profile, index) if index else None
        return Extraction(profile, usage, verification)
    except ExtractionError as exc:
        cause = exc.__cause__
        if isinstance(cause, SchemaInvalidOutput) and _schema_repair_checks(cause):
            return _repair_schema(shapes, cause, index)
        raise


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
    shapes: dict[str, Any],
    profile: dict[str, Any],
    failed: list[Check],
    index: SpecIndex | None = None,
) -> Extraction:
    """One repair call. A change outside the failed checks rejects the whole repair."""
    answer, usage = _call(build_repair_prompt(shapes, profile, failed))
    merged, rejected = constrain(copy.deepcopy(profile), answer, failed)
    _drop_system_fields(merged)
    return Extraction(merged, usage, verify(merged, index) if index else None, rejected)
