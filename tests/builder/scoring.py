"""Field-level comparison of an extracted profile with the hand-written expected profile.

Steps are matched by path (parameter names ignored) and parameter names, not by the model's ids;
binding names are replaced by the step that binds them; ``reason`` text is ignored.
"""

import json
import re

_REF = re.compile(r"\{([A-Za-z_]\w*)((?:\.[A-Za-z_]\w*)*)\}")


# Not scored: OpenAPI specs don't name rate-limit headers (Calendly's doesn't), so the model
# can't know them from the shapes it is given.
UNSCORED_SECTIONS = ("rate_limit",)


def _norm_path(path):
    return re.sub(r"\{[^}]*\}", "{}", path)


def _match_steps(expected, actual):
    """Return {actual step id: expected step id}, one to one."""
    pairs = []
    for i, e in enumerate(expected.get("steps", [])):
        for j, a in enumerate(actual.get("steps", [])):
            if _norm_path(e["path"]) == _norm_path(a["path"]):
                same = set(e["params"]) & set(a["params"])
                diff = set(e["params"]) ^ set(a["params"])
                pairs.append((len(same) - len(diff), -i, -j, e["id"], a["id"]))
    out = {}
    for *_, e_id, a_id in sorted(pairs, reverse=True):
        if a_id not in out and e_id not in out.values():
            out[a_id] = e_id
    return out


def _fields(profile, ids):
    step_id = lambda s: ids.get(s, f"extra:{s}")  # noqa: E731
    binds = {s["bind_as"]: step_id(s["id"]) for s in profile.get("steps", []) if s["bind_as"]}

    def ref(value):
        if not isinstance(value, str):
            return value
        return _REF.sub(lambda m: "{" + binds.get(m[1], m[1]) + m[2] + "}", value)

    out = {"result": profile["result"], "base_url": profile.get("base_url", "").rstrip("/")}
    for section in ("auth", "pagination", "rate_limit", "capabilities"):
        for key, value in profile.get(section, {}).items():
            out[f"{section}.{key}"] = value
    for s in profile.get("steps", []):
        base = f"step.{step_id(s['id'])}"
        out[f"{base}.method"] = s["method"]
        out[f"{base}.path"] = _norm_path(s["path"])
        for key, value in s["params"].items():
            out[f"{base}.params.{key}"] = ref(value)
        for value in s["path_bindings"].values():
            bound = value.split(".", 1)
            out[f"{base}.path_binding"] = ".".join([binds.get(bound[0], bound[0]), *bound[1:]])
        out[f"{base}.paginate"] = s["paginate"]
        out[f"{base}.extract"] = s["extract"]
        out[f"{base}.binds"] = bool(s["bind_as"])
        on_403 = s["on_403"]
        if isinstance(on_403, dict):
            on_403 = {**on_403, "fallback": step_id(on_403["fallback"])}
        out[f"{base}.on_403"] = on_403
    for model, rows in profile.get("mappings", {}).items():
        for row in rows:
            base = f"map.{model}.{step_id(row['step'])}.{row['target']}"
            out[f"{base}.source"] = row.get("source")
            out[f"{base}.transform"] = row["transform"]
    return {
        k: json.dumps(v, sort_keys=True)
        for k, v in out.items()
        if k.split(".")[0] not in UNSCORED_SECTIONS
    }


def score(expected, actual):
    """Return (share of expected fields matched, wrong or missing fields, extra field keys)."""
    ids = _match_steps(expected, actual)
    want = _fields(expected, {s["id"]: s["id"] for s in expected.get("steps", [])})
    got = _fields(actual, ids)
    wrong = {k: (v, got.get(k, "missing")) for k, v in want.items() if got.get(k) != v}
    return (len(want) - len(wrong)) / len(want), wrong, sorted(set(got) - set(want))
