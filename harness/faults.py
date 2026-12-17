"""Fault injection on top of the egress guard (usually in replay mode).

Every request still passes the guard first (method, host, replay lookup); a matching fault then
replaces or mutates the response. Pages are counted per path by distinct URL, so retries of the
same page see the same page number. The guard's exchange log is updated to what the connector
actually received, so the replay assertions see the injected responses.
"""

import json
from dataclasses import dataclass, field
from typing import Any

import httpx

from ce_runtime.egress import EgressTransport, Exchange, canonical_query
from ce_runtime.jsonpath import find


@dataclass
class Fault:
    path: str
    page: int = 1
    status: int | None = None
    headers: dict[str, str] | None = None
    body: Any = None
    times: int | None = None  # None: every time the page is requested
    repeat_cursor: bool = False  # serve the previous page's next-page link again
    used: int = field(default=0, init=False)

    def active(self, path: str, page: int) -> bool:
        if self.path != path or self.page != page:
            return False
        return self.times is None or self.used < self.times


def _set(body: Any, path: str, value: Any) -> None:
    """Set a simple ``$.a.b`` path."""
    parts = path.removeprefix("$.").split(".")
    node = body
    for part in parts[:-1]:
        node = node[part]
    node[parts[-1]] = value


class FaultTransport(httpx.BaseTransport):
    def __init__(
        self,
        inner: EgressTransport,
        faults: list[Fault],
        next_path: str = "$.pagination.next_page",
    ) -> None:
        self.inner = inner
        self.faults = faults
        self.next_path = next_path
        self._pages: dict[str, list[str]] = {}
        self._last_next: dict[str, str] = {}

    @property
    def exchanges(self) -> list[Exchange]:
        return self.inner.exchanges

    @property
    def tag(self) -> str:
        return self.inner.tag

    @tag.setter
    def tag(self, value: str) -> None:
        self.inner.tag = value

    def _page(self, path: str, query: str) -> int:
        seen = self._pages.setdefault(path, [])
        key = canonical_query(query)
        if key not in seen:
            seen.append(key)
        return seen.index(key) + 1

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        resp = self.inner.handle_request(request)
        path = request.url.path
        page = self._page(path, request.url.query.decode())
        fault = next((f for f in self.faults if f.active(path, page)), None)
        body = _json(resp)
        previous_next = self._last_next.get(path)
        if body is not None:
            found = find(body, self.next_path)
            if found and found[0]:
                self._last_next[path] = found[0]
        if fault is None:
            return resp
        fault.used += 1
        if fault.status is not None:
            payload = fault.body if fault.body is not None else {"title": "injected fault"}
            out = httpx.Response(
                fault.status, headers=fault.headers or {}, json=payload, request=request
            )
            self._log(out.status_code, payload)
            return out
        if fault.repeat_cursor and body is not None and previous_next:
            _set(body, self.next_path, previous_next)
            out = httpx.Response(resp.status_code, json=body, request=request)
            self._log(out.status_code, body)
            return out
        return resp

    def _log(self, status: int, body: Any) -> None:
        last = self.inner.exchanges[-1]
        last.status, last.body = status, body

    def close(self) -> None:
        self.inner.close()


def _json(resp: httpx.Response) -> Any:
    try:
        return json.loads(resp.content) if resp.content else None
    except ValueError:
        return None
