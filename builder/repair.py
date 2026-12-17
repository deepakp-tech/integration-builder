"""Keeps a repair inside its scope: only the steps, mappings or pagination a failed check names may
change. Anything else rejects the repair. Reworded mapping ``reason`` text is ignored (the original
is kept), and order is taken from the original profile."""

from typing import Any

from builder.verify import Check
from schema import UsageMetric, User

_MODELS = {"User": User, "UsageMetric": UsageMetric}
Key = tuple[str, str, str]  # model, step, target


def _rows(profile: dict[str, Any]) -> dict[Key, list[dict[str, Any]]]:
    out: dict[Key, list[dict[str, Any]]] = {}
    for model, rows in profile.get("mappings", {}).items():
        for row in rows:
            out.setdefault((model, row["step"], row["target"]), []).append(row)
    return out


def _bare(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: v for k, v in r.items() if k != "reason"} for r in rows]


def constrain(
    original: dict[str, Any], answer: dict[str, Any], failed: list[Check]
) -> tuple[dict[str, Any], list[str]]:
    """The original with the allowed changes applied, or the original and why it was rejected."""
    mappings = {(c.model, c.mapping_step, c.field) for c in failed if c.model}
    steps = {c.step_id for c in failed if not c.model and not c.part}
    pagination = any(c.part == "pagination" for c in failed)
    capabilities = any(c.part == "capabilities" for c in failed)
    rejected: list[str] = []

    for key in sorted(set(original) | set(answer)):
        if (
            key in ("steps", "mappings")
            or (key == "pagination" and pagination)
            or (key == "capabilities" and capabilities)
        ):
            continue
        if original.get(key) != answer.get(key):
            rejected.append(f"changed {key}")

    old_steps = {s["id"]: s for s in original.get("steps", [])}
    new_steps = {s["id"]: s for s in answer.get("steps", [])}
    if list(old_steps) != list(new_steps):
        rejected.append("added, removed or reordered steps")
    for sid, step in old_steps.items():
        if sid in new_steps and new_steps[sid] != step and sid not in steps:
            rejected.append(f"changed step {sid}")

    old_rows, new_rows = _rows(original), _rows(answer)
    for key in sorted(set(old_rows) | set(new_rows)):
        model, step, target = key
        if _bare(old_rows.get(key, [])) == _bare(new_rows.get(key, [])):
            continue
        if key not in mappings:
            rejected.append(f"changed mapping {model}.{target} of step {step}")
        elif not new_rows.get(key) and _MODELS[model].model_fields[target].is_required():
            rejected.append(f"removed required mapping {model}.{target} of step {step}")
    if rejected:
        return original, rejected

    merged = dict(original)
    if pagination and "pagination" in answer:
        merged["pagination"] = answer["pagination"]
    if capabilities and "capabilities" in answer:
        merged["capabilities"] = answer["capabilities"]
    merged["steps"] = [new_steps[sid] if sid in steps else step for sid, step in old_steps.items()]
    merged["mappings"] = {}
    for model, rows in original.get("mappings", {}).items():
        out, done = [], set()
        for row in rows:
            key = (model, row["step"], row["target"])
            if key not in mappings:
                out.append(row)
            elif key not in done:
                out.extend(new_rows.get(key, []))
                done.add(key)
        merged["mappings"][model] = out
    return merged, []
