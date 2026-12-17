"""Why a data check held a run: which check, which entity, in plain words. Built from check names,
step ids and field paths only, never from a check's detail, which can quote record values."""

import re

from harness.assertions import JobOutcome

_MISSING = re.compile(r"^\w+\.(\w+): (\S+) missing in step (\S+)$")

_MESSAGES = {
    "provenance": "Some {entity} in the results can't be traced back to what the app sent.",
    "pagination": "Not every page of {entity} was read.",
    "counts": "The number of {entity} produced doesn't match the number the app sent.",
    "entity_results": "What we recorded about reading {entity} doesn't match what the app sent.",
}


def hold_reasons(out: JobOutcome) -> list[dict[str, str]]:
    reasons: list[dict[str, str]] = []
    quarantined = out.mapped is not None and out.mapped.run_quarantined
    if quarantined:
        found = _MISSING.match(out.mapped.quarantine_reason or "")
        field, source, step = found.groups() if found else ("", "", "data")
        what = f"the field {source} (needed for {field})" if found else "a required field"
        reasons.append(
            {
                "check": "required_field",
                "entity": step,
                "message": f"Some {step.replace('_', ' ')} records are missing {what}.",
            }
        )
    for check in out.checks:
        if check.ok or (quarantined and check.name == "counts"):
            continue  # counts can't be compared once a run is quarantined: not a second cause
        for entity in check.entities or ("data",):
            template = _MESSAGES.get(check.name, "A check on {entity} didn't pass.")
            message = template.format(entity=entity.replace("_", " "))
            reasons.append({"check": check.name, "entity": entity, "message": message})
    return reasons
