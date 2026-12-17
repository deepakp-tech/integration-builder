"""Egress guard: the only way a connector reaches a vendor.

An httpx transport that allows GET and HEAD to the confirmed vendor origin only (same scheme, host
and port, under the base path). Everything else raises ``EgressBlocked`` and is logged with the
reason. The guard adds the auth header itself from a token given at construction; the token is
never logged, never stored in recordings, never placed in errors, and never set on the caller's
request object.

Modes:
- ``live``: send to the vendor.
- ``record``: send, then save each exchange (host-free request, no request headers, an allowlist
  of response headers; ``scrub`` applied to the body, ``scrub_request`` to the path and query)
  as one JSON file in ``recordings_dir``.
- ``replay``: serve saved exchanges; no token, no network. A miss raises ``ReplayMiss``.
"""

import hashlib
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

import httpx

from ce_runtime.errors import CERuntimeError

log = logging.getLogger("ce_runtime.egress")

ALLOWED_METHODS = frozenset({"GET", "HEAD"})
MODES = ("live", "record", "replay")
SAFE_RESPONSE_HEADERS = frozenset(
    {
        "content-type",
        "retry-after",
        "x-ratelimit-limit",
        "x-ratelimit-remaining",
        "x-ratelimit-reset",
        "ratelimit",
        "ratelimit-limit",
        "ratelimit-remaining",
        "ratelimit-reset",
        "ratelimit-policy",
    }
)
REDACTED = "[REDACTED]"


class EgressBlocked(CERuntimeError):
    """The request was not sent: wrong method, wrong host or a redirect off the host."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(f"egress blocked ({reason}): {detail}")
        self.reason = reason


class ReplayMiss(CERuntimeError):
    """Replay mode has no recording for this request."""


class _Secret:
    """Holds the token; its repr never shows it."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def __repr__(self) -> str:
        return "_Secret(***)"

    def reveal(self) -> str:
        return self._value


@dataclass
class Exchange:
    """One request as the connector saw it: host-free, no headers."""

    method: str
    path: str
    query: str
    status: int
    body: Any  # parsed JSON, or None when the body is not JSON
    tag: str = ""  # why the request was made, e.g. "connection_test" or "test_run"


def canonical_query(query: str) -> str:
    return urlencode(sorted(parse_qsl(query, keep_blank_values=True)))


def request_key(method: str, path: str, query: str) -> str:
    raw = f"{method.upper()} {path}?{canonical_query(query)}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def _origin(scheme: str, host: str, port: int | None) -> tuple[str, str, int]:
    default = 443 if scheme == "https" else 80
    return scheme.lower(), host.lower().rstrip("."), port or default


class EgressTransport(httpx.BaseTransport):
    def __init__(
        self,
        base_url: str,
        *,
        token: str | None = None,
        mode: str = "live",
        recordings_dir: str | Path | None = None,
        inner: httpx.BaseTransport | None = None,
        scrub: Callable[[Any], Any] | None = None,
        scrub_request: Callable[[str], str] | None = None,
    ) -> None:
        if mode not in MODES:
            raise ValueError(f"unknown egress mode {mode!r}; expected one of {MODES}")
        base = urlsplit(base_url)
        if base.scheme != "https" or not base.hostname:
            raise ValueError("the confirmed vendor base URL must be https://host")
        if mode in ("record", "replay") and recordings_dir is None:
            raise ValueError(f"{mode} mode needs recordings_dir")
        if mode in ("live", "record") and not token:
            raise ValueError(f"{mode} mode needs a token")
        self.mode = mode
        self._origin = _origin(base.scheme, base.hostname, base.port)
        self._prefix = base.path.rstrip("/")
        self._token = _Secret(token) if token else None
        self._dir = Path(recordings_dir) if recordings_dir is not None else None
        self._inner = inner if inner is not None else httpx.HTTPTransport()
        self._scrub = scrub
        self._scrub_request = scrub_request
        self.exchanges: list[Exchange] = []
        self.tag = ""  # set by the caller; copied onto every exchange logged after that
        if self._dir is not None and mode == "record":
            self._dir.mkdir(parents=True, exist_ok=True)

    @property
    def recordings_dir(self) -> Path | None:
        return self._dir

    def __repr__(self) -> str:
        return f"EgressTransport(mode={self.mode!r}, host={self._origin[1]!r})"

    # --- checks ---------------------------------------------------------------------

    def _block(self, reason: str, request: httpx.Request, detail: str) -> EgressBlocked:
        log.warning(
            json.dumps(
                {
                    "event": "egress_blocked",
                    "reason": reason,
                    "method": request.method,
                    "host": request.url.host,
                    "path": request.url.path,
                    "detail": detail,
                }
            )
        )
        return EgressBlocked(reason, detail)

    def _on_host(self, url: httpx.URL) -> bool:
        if _origin(url.scheme, url.host, url.port) != self._origin:
            return False
        if url.userinfo:
            return False
        path = url.path
        return not self._prefix or path == self._prefix or path.startswith(self._prefix + "/")

    def _check(self, request: httpx.Request) -> None:
        if request.method.upper() not in ALLOWED_METHODS:
            raise self._block("method_not_allowed", request, f"{request.method} is not allowed")
        if not self._on_host(request.url):
            raise self._block("host_not_allowed", request, f"{request.url.host} is not confirmed")

    def _check_redirect(self, request: httpx.Request, resp: httpx.Response) -> None:
        location = resp.headers.get("location")
        if not (300 <= resp.status_code < 400 and location):
            return
        target = httpx.URL(urljoin(str(request.url), location))
        if not self._on_host(target):
            raise self._block("redirect_off_host", request, f"redirect to {target.host}")

    # --- scrubbing ------------------------------------------------------------------

    def _redact(self, text: str) -> str:
        if self._token is None:
            return text
        return text.replace(self._token.reveal(), REDACTED)

    def _redact_bytes(self, content: bytes) -> bytes:
        if self._token is None:
            return content
        return content.replace(self._token.reveal().encode(), REDACTED.encode())

    # --- transport ------------------------------------------------------------------

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self._check(request)
        method, path, query = request.method.upper(), request.url.path, request.url.query.decode()
        if self.mode == "replay":
            resp = self._replay(request, method, path, query)
        else:
            resp = self._send(request)
            self._check_redirect(request, resp)
        body = _json_or_none(resp.content)
        self.exchanges.append(
            Exchange(method, path, canonical_query(query), resp.status_code, body, self.tag)
        )
        if self.mode == "record":
            self._save(method, path, query, resp, body)
        return resp

    def _send(self, request: httpx.Request) -> httpx.Response:
        headers = [(k, v) for k, v in request.headers.multi_items() if k.lower() != "authorization"]
        upstream = httpx.Request(
            request.method,
            request.url,
            headers=headers,
            content=request.content,
            extensions=request.extensions,
        )
        assert self._token is not None
        upstream.headers["Authorization"] = f"Bearer {self._token.reveal()}"
        error: httpx.RequestError | None = None
        try:
            raw = self._inner.handle_request(upstream)
            raw.read()
        except httpx.RequestError as e:
            # The upstream request carries the token: rebuild the error on the caller's request,
            # and raise it outside this block so the original is not chained as its context.
            error = type(e)(self._redact(str(e)), request=request)
        finally:
            del upstream
        if error is not None:
            raise error
        headers_out = [(k, self._redact(v)) for k, v in raw.headers.multi_items()]
        headers_out = [(k, v) for k, v in headers_out if k.lower() != "content-encoding"]
        headers_out = [(k, v) for k, v in headers_out if k.lower() != "content-length"]
        return httpx.Response(
            raw.status_code,
            headers=headers_out,
            content=self._redact_bytes(raw.content),
            request=request,
        )

    def _save(self, method: str, path: str, query: str, resp: httpx.Response, body: Any) -> None:
        assert self._dir is not None
        headers = {
            k.lower(): v for k, v in resp.headers.items() if k.lower() in SAFE_RESPONSE_HEADERS
        }
        response: dict[str, Any] = {"status": resp.status_code, "headers": headers}
        if body is not None:
            response["json"] = self._scrub(body) if self._scrub else body
        else:
            response["text"] = resp.text
        if self._scrub_request:  # IDs in the path or query are aliased; the key uses the alias
            path, query = self._scrub_request(path), self._scrub_request(canonical_query(query))
        record = {
            "request": {"method": method, "path": path, "query": canonical_query(query)},
            "response": response,
        }
        text = self._redact(json.dumps(record, indent=2, ensure_ascii=False, sort_keys=True))
        (self._dir / f"{request_key(method, path, query)}.json").write_text(text + "\n")

    def _replay(self, request: httpx.Request, method: str, path: str, query: str) -> httpx.Response:
        assert self._dir is not None
        file = self._dir / f"{request_key(method, path, query)}.json"
        if not file.exists():
            log.warning(json.dumps({"event": "replay_miss", "method": method, "path": path}))
            raise ReplayMiss(f"no recording for {method} {path}")
        saved = json.loads(file.read_text())["response"]
        headers = dict(saved.get("headers", {}))
        if "json" in saved:
            content = json.dumps(saved["json"]).encode()
            headers.setdefault("content-type", "application/json")
        else:
            content = saved.get("text", "").encode()
        return httpx.Response(saved["status"], headers=headers, content=content, request=request)

    def close(self) -> None:
        self._inner.close()


def _json_or_none(content: bytes) -> Any:
    if not content:
        return None
    try:
        return json.loads(content)
    except ValueError:
        return None
