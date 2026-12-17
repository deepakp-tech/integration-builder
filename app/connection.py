"""Connection test: does the vendor accept the token, and is it an admin's?

Two GET requests only, through the client the caller passes (the egress guard in production):
the current-user call (the profile's ``bind_as`` step) and that user's own membership (the first
member step, filtered to the caller). The filter is read from the member step's
``source_user_id`` mapping: for ``$.user.uri`` the query is ``user=<me.uri>``.

The role comes from the member step's own ``role`` mapping: ``admin`` → admin token, anything
else → user token. When the role can't be read, the answer is unknown (``token_role`` None),
never "user". Implemented for Calendly only (``ROLE_CHECK_HOSTS``); for other apps nothing is
sent and the role is unknown.
"""

import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.people import mapping, member_steps
from ce_runtime.client import Client
from ce_runtime.errors import CERuntimeError
from ce_runtime.jsonpath import find
from ce_runtime.transforms import TransformError, apply
from schema import Role, TokenRole

ROLE_CHECK_HOSTS = frozenset({"api.calendly.com"})  # other apps: role reported as unknown
_TEMPLATE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z0-9_.]+)\}")


@dataclass
class ConnectionResult:
    outcome: str  # "admin" | "user" | "rejected" | "unknown"
    token_role: TokenRole | None
    technical: dict[str, Any] | None  # the current-user call: method, path, status
    requests: list[dict[str, Any]] = field(default_factory=list)  # method, path, status each


class _Unknown(Exception):
    pass


def _first(body: Any, path: str) -> Any:
    found = find(body, path) if body is not None else []
    return found[0] if found else None


def _resolve(value: Any, bind_as: str, me: dict[str, Any]) -> Any:
    if not isinstance(value, str):
        return value

    def sub(m: re.Match) -> str:
        if m.group(1) != bind_as:
            raise _Unknown(f"cannot resolve {m.group(0)} in a connection test")
        found = _first(me, "$." + m.group(2))
        if found is None:
            raise _Unknown(f"no value for {m.group(0)}")
        return str(found)

    return _TEMPLATE.sub(sub, value)


def _json(resp: httpx.Response) -> Any:
    try:
        return resp.json()
    except ValueError:
        return None


def check_token(profile: dict[str, Any], client: Client) -> ConnectionResult:
    me_step = next((s for s in profile["steps"] if s["bind_as"]), None)
    members = member_steps(profile)
    requests: list[dict[str, Any]] = []
    technical: dict[str, Any] | None = None

    def get(path: str, params: dict[str, Any] | None = None) -> httpx.Response:
        resp = client.get(client.base_url + path, params=params)
        requests.append({"method": "GET", "path": path, "status": resp.status_code})
        return resp

    def done(outcome: str, role: TokenRole | None = None) -> ConnectionResult:
        return ConnectionResult(outcome, role, technical, requests)

    if urlsplit(profile["base_url"]).hostname not in ROLE_CHECK_HOSTS:
        return done("unknown")  # the own-membership lookup is only known to work for Calendly
    if me_step is None or not members or me_step["path_bindings"]:
        return done("unknown")
    try:
        resp = get(me_step["path"])
        technical = dict(requests[-1])
        if resp.status_code == 401:
            return done("rejected")
        if not resp.is_success:
            return done("unknown")
        me = _first(_json(resp), me_step["extract"])
        if not isinstance(me, dict):
            return done("unknown")

        step = next(s for s in profile["steps"] if s["id"] == members[0])
        id_map, role_map = (
            mapping(profile, step["id"], "source_user_id"),
            mapping(profile, step["id"], "role"),
        )
        if not id_map or not role_map or not role_map.get("source") or step["path_bindings"]:
            return done("unknown")
        parts = id_map["source"].removeprefix("$.").split(".")
        if len(parts) < 2:
            return done("unknown")  # the member record does not name its user by a sub-field
        me_value = me.get(parts[-1])
        if me_value is None:
            return done("unknown")
        params = {k: _resolve(v, me_step["bind_as"], me) for k, v in step["params"].items()}
        params[parts[0]] = me_value

        resp = get(step["path"], params)
        if resp.status_code == 401:
            return done("rejected")
        if resp.status_code == 403:
            return done("user", TokenRole.user)  # can't read members: not an admin
        if not resp.is_success:
            return done("unknown")
        rows = find(_json(resp), step["extract"]) if _json(resp) is not None else []
        mine = [r for r in rows if _first(r, id_map["source"]) == me_value]
        if not mine:
            return done("unknown")
        role = apply(role_map["transform"], _first(mine[0], role_map["source"]))
    except (_Unknown, httpx.HTTPError, CERuntimeError, TransformError):
        return done("unknown")
    if role == Role.admin:
        return done("admin", TokenRole.admin)
    return done("user", TokenRole.user)
