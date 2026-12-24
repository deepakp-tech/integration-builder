"""What a plan lacks even when every field it names exists in the spec: ``builder.verify`` checks
that what is there is right, this checks that nothing needed is absent."""

from typing import Any
from urllib.parse import urlsplit

_USER = ("source_user_id", "email", "status", "role")
_USAGE = ("user_ref", "metric", "value", "period_start", "is_proxy")


def plan_gaps(profile: dict[str, Any], spec_base_url: str | None) -> list[str]:
    """Plain reasons the plan can't be used; empty when it can. A plan with no user step would
    otherwise test clean and report 0 members."""
    if profile["result"] != "supported":
        return []
    gaps = []
    for model, needed in (("User", _USER), ("UsageMetric", _USAGE)):
        steps: dict[str, set[str]] = {}
        for row in profile["mappings"][model]:
            steps.setdefault(row["step"], set()).add(row["target"])
        if not steps:
            gaps.append(f"no {model} records are read")
        for step, have in steps.items():
            if missing := [t for t in needed if t not in have]:
                gaps.append(f"{step} is missing {', '.join(missing)}")
    # The key is sent to this host, so it comes from the spec, never from the model.
    if spec_base_url and urlsplit(profile["base_url"]).netloc != urlsplit(spec_base_url).netloc:
        gaps.append("the plan names a different host from the API description")
    return gaps
