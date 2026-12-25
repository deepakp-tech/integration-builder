"""An invented Calendly account for the reviewer's sample run. Nothing here reaches the network.

Only Calendly's answers are invented. The requests still pass the real egress guard, are recorded,
and go through the same checks, fault tests and approvals as a live account. Meeting dates are
worked out from today, so the sample never goes out of date.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode

import httpx

from ce_runtime.client import Client

API = "https://api.calendly.com"
ORG = f"{API}/organizations/00000000-0000-4000-8000-00000000aaaa"
SAMPLE_KEY = "sample-run-no-real-key"  # not a secret: it opens nothing
MEMBERS, INVITED, ACTIVE = 24, 2, 18  # ACTIVE: members who hosted a meeting in the last 30 days
JOINED = "2026-01-05T10:00:00.000000Z"

_FIRST = "Ada Bo Cleo Dev Esme Finn Gia Hal Ines Jo Kai Lux Mika Nia Oren Pia Quin Rhea".split()
_LAST = "Ashgrove Brightwater Coppice Dunmore Everly Fairbank Glenholm".split()


def _id(kind: int, n: int) -> str:
    return f"00000000-0000-4000-8000-{kind:04d}{n:08d}"


def _user(n: int) -> dict[str, Any]:
    first, last = _FIRST[n % len(_FIRST)], _LAST[n % len(_LAST)]
    return {
        "uri": f"{API}/users/{_id(1, n)}",
        "name": f"{first} {last}",
        "email": f"{first}.{last}@example.com".lower(),
        "slug": f"{first}-{last}".lower(),
        "timezone": "Etc/UTC",
        "created_at": JOINED,
        "updated_at": JOINED,
    }


def _membership(n: int) -> dict[str, Any]:
    return {
        "uri": f"{API}/organization_memberships/{_id(2, n)}",
        "role": "owner" if n == 0 else "admin" if n == 1 else "user",
        "organization": ORG,
        "user": _user(n),
        "created_at": JOINED,
        "updated_at": JOINED,
    }


def _invitation(n: int) -> dict[str, Any]:
    return {
        "uri": f"{ORG}/invitations/{_id(3, n)}",
        "organization": ORG,
        "email": f"invited{n + 1}@example.com",
        "status": "pending",
        "created_at": JOINED,
        "updated_at": JOINED,
        "last_sent_at": None,
    }


def _events(now: datetime) -> list[dict[str, Any]]:
    """One to three meetings for each active member, 2 to 25 days ago."""
    out = []
    for n in range(ACTIVE):
        for k in range(1 + n % 3):
            day = now - timedelta(days=2 + (n * 5 + k * 7) % 24)
            start = day.replace(hour=9 + n % 8, minute=0, second=0, microsecond=0)
            user = _user(n)
            out.append(
                {
                    "uri": f"{API}/scheduled_events/{_id(4, n * 10 + k)}",
                    "name": "Intro call",
                    "status": "active",
                    "start_time": start.strftime("%Y-%m-%dT%H:%M:%S.000000Z"),
                    "end_time": (start + timedelta(minutes=30)).strftime(
                        "%Y-%m-%dT%H:%M:%S.000000Z"
                    ),
                    "created_at": JOINED,
                    "updated_at": JOINED,
                    "event_memberships": [
                        {
                            "user": user["uri"],
                            "user_email": user["email"],
                            "user_name": user["name"],
                        }
                    ],
                }
            )
    return sorted(out, key=lambda e: e["start_time"])


def _page(request: httpx.Request, rows: list[dict[str, Any]]) -> httpx.Response:
    params = dict(parse_qsl(request.url.query.decode()))
    try:
        size = min(100, max(1, int(params.get("count", 20))))
        start = max(0, int(params.get("page_token", "0")))
    except ValueError:
        return httpx.Response(400, json={"title": "Invalid Argument"})
    token = str(start + size) if start + size < len(rows) else None
    url = request.url.copy_with(query=None)
    return httpx.Response(
        200,
        json={
            "collection": rows[start : start + size],
            "pagination": {
                "count": len(rows[start : start + size]),
                "next_page": f"{url}?{urlencode({**params, 'page_token': token})}"
                if token
                else None,
                "next_page_token": token,
                "previous_page": None,
                "previous_page_token": None,
            },
        },
    )


def answer(request: httpx.Request) -> httpx.Response:
    path, params = request.url.path, request.url.params
    if path == "/users/me" or path == httpx.URL(_user(0)["uri"]).path:
        return httpx.Response(200, json={"resource": {**_user(0), "current_organization": ORG}})
    if path == "/organization_memberships":
        rows = [_membership(n) for n in range(MEMBERS)]
        user = params.get("user")
        return _page(request, [m for m in rows if not user or m["user"]["uri"] == user])
    if path == httpx.URL(ORG).path + "/invitations":
        return _page(request, [_invitation(n) for n in range(INVITED)])
    if path == "/scheduled_events":
        user = params.get("user")
        low, high = params.get("min_start_time", ""), params.get("max_start_time", "9")
        rows = [
            e
            for e in _events(datetime.now(UTC))
            if low <= e["start_time"] <= high
            and (not user or e["event_memberships"][0]["user"] == user)
        ]
        return _page(request, rows)
    return httpx.Response(404, json={"title": "Resource Not Found"})


def sample_vendor_client(base_url: str, token: str, job_dir: Path) -> Client:
    """Same shape as ``recording_vendor_client``, but the far end is ``answer``, not the network."""
    if base_url.rstrip("/") != API:
        raise ValueError("the sample run only stands in for Calendly")
    return Client.for_vendor(
        base_url,
        token=token,
        mode="record",
        recordings_dir=job_dir / "recordings",
        inner=httpx.MockTransport(answer),
    )
