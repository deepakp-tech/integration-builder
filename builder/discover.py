"""Find an app's OpenAPI spec (FR1): llms.txt links, /openapi.json, /openapi.yaml, common paths.

Only HTTPS hosts on the allowlist are fetched (the docs host plus known doc platforms); redirects
are re-checked hop by hop. A candidate that is an HTML index of specs is followed one level.
"""

import ipaddress
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

from builder.spec_index import SpecError, parse, spec_hash

NEEDS_SPEC_MESSAGE = (
    "We couldn’t find a machine-readable API description for this app. "
    "A CloudEagle engineer will take it from here."
)
APPS_FILE = Path(__file__).resolve().parents[1] / "configs" / "apps.json"
DOC_PLATFORMS = ("stoplight.io", "readme.io", "readme.com", "redocly.com", "redoc.ly")
ENTRY_PATHS = ("/openapi.json", "/openapi.yaml")
COMMON_PATHS = (
    "/swagger.json",
    "/swagger.yaml",
    "/api/openapi.json",
    "/api-docs/openapi.json",
    "/v3/api-docs",
    "/docs/openapi.json",
    "/.well-known/openapi.json",
)
MAX_BYTES = 10 * 1024 * 1024
MAX_REDIRECTS = 5
MAX_LINKS = 10
_LINK = re.compile(r"""\]\(\s*([^)\s]+)|href=["']([^"']+)["']|(https?://[^\s)\]"'<>]+)""")
_SPEC_LINK = re.compile(r"(\.(json|ya?ml)|openapi|swagger)([?#].*)?$", re.I)


@dataclass
class Found:
    url: str
    raw: bytes = field(repr=False)
    spec: dict[str, Any] = field(repr=False)
    sha256: str
    tried: list[str]


@dataclass
class NeedsSpec:
    tried: list[str]
    state: str = "NEEDS_SPEC"
    message: str = NEEDS_SPEC_MESSAGE


def _safe_host(host: str | None) -> bool:
    if not host or "." not in host or host.endswith((".local", ".internal", ".localhost")):
        return False
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return True
    return False


class _Fetcher:
    def __init__(self, client: httpx.Client, docs_host: str) -> None:
        self.client, self.docs_host = client, docs_host
        self.tried: list[str] = []

    def allowed(self, url: str) -> bool:
        try:
            u = urlsplit(url)
            host = u.hostname
            port = u.port
        except ValueError:
            return False
        if u.scheme != "https" or u.username or port not in (None, 443) or not _safe_host(host):
            return False
        return host == self.docs_host or any(
            host == p or host.endswith("." + p) for p in DOC_PLATFORMS
        )

    def get(self, url: str) -> tuple[str, bytes] | None:
        for _ in range(MAX_REDIRECTS + 1):
            if not self.allowed(url) or url in self.tried:
                return None
            self.tried.append(url)
            try:
                with self.client.stream("GET", url, follow_redirects=False) as r:
                    if r.is_redirect:
                        url = urljoin(url, r.headers.get("location", ""))
                        continue
                    if r.status_code != 200:
                        return None
                    body = bytearray()
                    for chunk in r.iter_bytes():
                        body.extend(chunk)
                        if len(body) > MAX_BYTES:
                            return None
                    return url, bytes(body)
            except httpx.HTTPError:
                return None
        return None


def _links(base: str, text: str) -> list[str]:
    out: list[str] = []
    for groups in _LINK.findall(text):
        link = next(g for g in groups if g).rstrip(".,:")
        if _SPEC_LINK.search(link) and not link.endswith(".md"):
            url = urljoin(base, link)
            if url not in out:
                out.append(url)
    return out[:MAX_LINKS]


def _parsed(url: str, raw: bytes) -> tuple[str, bytes, dict] | None:
    try:
        return url, raw, parse(raw)
    except SpecError:
        return None


def _gets(spec: dict) -> int:
    return sum(1 for item in spec["paths"].values() if "get" in item)


def _try(fetcher: _Fetcher, url: str) -> tuple[str, bytes, dict] | None:
    got = fetcher.get(url)
    if got is None:
        return None
    final, raw = got
    if found := _parsed(final, raw):
        return found
    if not raw.lstrip()[:20].lower().startswith((b"<!doctype html", b"<html", b"<a ")):
        return None
    specs = []
    for link in _links(final, raw.decode("utf-8", "replace")):
        if sub := fetcher.get(link):
            if parsed := _parsed(*sub):
                specs.append(parsed)
    return max(specs, key=lambda s: _gets(s[2])) if specs else None


def _docs_url(app_or_url: str, apps_file: Path) -> str | None:
    if "://" in app_or_url:
        return app_or_url
    apps = json.loads(apps_file.read_text())
    entry = apps.get(app_or_url.strip().lower())
    return entry["docs_url"] if entry else None


def discover(
    app_or_url: str, client: httpx.Client, apps_file: Path = APPS_FILE
) -> Found | NeedsSpec:
    """Return the first parseable spec for an app name or docs URL, or ``NeedsSpec``."""
    docs_url = _docs_url(app_or_url, apps_file)
    if docs_url is None:
        return NeedsSpec(tried=[])
    host = urlsplit(docs_url).hostname or ""
    fetcher = _Fetcher(client, host)
    if not fetcher.allowed(docs_url):
        return NeedsSpec(tried=[])
    root = f"https://{host}"

    def candidates():
        if llms := fetcher.get(f"{root}/llms.txt"):
            yield from _links(llms[0], llms[1].decode("utf-8", "replace"))
        for path in ENTRY_PATHS + COMMON_PATHS:
            yield root + path

    for url in candidates():
        if found := _try(fetcher, url):
            final, raw, spec = found
            return Found(final, raw, spec, spec_hash(raw), fetcher.tried)
    return NeedsSpec(tried=fetcher.tried)
