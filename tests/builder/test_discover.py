"""T04 criteria 1-4: discovery order, allowlist, NEEDS_SPEC, hashing. All HTTP is mocked."""

import hashlib
import json

import httpx
import pytest

from builder.discover import NEEDS_SPEC_MESSAGE, Found, NeedsSpec, discover
from builder.spec_index import SpecError, parse, spec_hash

SPEC = {
    "openapi": "3.1.0",
    "info": {"title": "T", "version": "1"},
    "paths": {"/users/me": {"get": {"responses": {}}}},
}
SPEC_BYTES = json.dumps(SPEC).encode()
DOCS = "https://docs.vendor.test"


class Site:
    def __init__(self, pages):
        self.pages = pages
        self.urls: list[str] = []

    def client(self):
        def handler(request):
            url = str(request.url)
            self.urls.append(url)
            if url not in self.pages:
                return httpx.Response(404, text="no")
            page = self.pages[url]
            if isinstance(page, httpx.Response):
                return page
            return httpx.Response(200, content=page)

        return httpx.Client(transport=httpx.MockTransport(handler))


def paths(site):
    return [u.removeprefix(DOCS) for u in site.urls]


def test_order_llms_then_openapi_json_yaml_then_common_paths():
    site = Site({})
    result = discover(DOCS, site.client())
    assert isinstance(result, NeedsSpec)
    assert paths(site)[:3] == ["/llms.txt", "/openapi.json", "/openapi.yaml"]
    assert "/swagger.json" in paths(site)[3:]


def test_llms_link_wins():
    site = Site(
        {
            f"{DOCS}/llms.txt": b"- [Spec](https://docs.vendor.test/files/api.json): spec",
            f"{DOCS}/files/api.json": SPEC_BYTES,
            f"{DOCS}/openapi.json": SPEC_BYTES,
        }
    )
    result = discover(DOCS, site.client())
    assert isinstance(result, Found)
    assert result.url == f"{DOCS}/files/api.json"
    assert paths(site) == ["/llms.txt", "/files/api.json"]


def test_yaml_spec_parses():
    body = (
        b"openapi: 3.0.0\ninfo: {title: t, version: '1'}\npaths:\n  /x:\n    get: {responses: {}}\n"
    )
    result = discover(DOCS, Site({f"{DOCS}/openapi.yaml": body}).client())
    assert isinstance(result, Found) and result.url == f"{DOCS}/openapi.yaml"
    assert "/x" in result.spec["paths"]


def test_html_index_page_links_followed_once_and_biggest_spec_chosen():
    small = json.dumps({"openapi": "3.1.0", "paths": {"/token": {"post": {}}}}).encode()
    site = Site(
        {
            f"{DOCS}/openapi.json": httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text='<a href="specs/oauth.json">o</a><a href="specs/api.json">a</a>',
            ),
            f"{DOCS}/specs/oauth.json": small,
            f"{DOCS}/specs/api.json": SPEC_BYTES,
        }
    )
    result = discover(DOCS, site.client())
    assert result.url == f"{DOCS}/specs/api.json"


@pytest.mark.parametrize(
    "link",
    [
        "https://evil.example.com/openapi.json",
        "http://docs.vendor.test/openapi2.json",
        "https://169.254.169.254/openapi.json",
        "https://docs.vendor.test.evil.example.com/openapi.json",
    ],
)
def test_allowlist_blocks_links(link):
    site = Site({f"{DOCS}/llms.txt": f"[s]({link})".encode(), link: SPEC_BYTES})
    assert isinstance(discover(DOCS, site.client()), NeedsSpec)
    assert link not in site.urls


def test_known_doc_platform_allowed():
    link = "https://acme.stoplight.io/openapi.json"
    site = Site({f"{DOCS}/llms.txt": f"[s]({link})".encode(), link: SPEC_BYTES})
    assert discover(DOCS, site.client()).url == link


def test_redirect_to_foreign_host_not_followed():
    evil = "https://evil.example.com/openapi.json"
    site = Site(
        {
            f"{DOCS}/openapi.json": httpx.Response(302, headers={"location": evil}),
            evil: SPEC_BYTES,
        }
    )
    assert isinstance(discover(DOCS, site.client()), NeedsSpec)
    assert evil not in site.urls


@pytest.mark.parametrize(
    "url", ["http://docs.vendor.test", "https://127.0.0.1", "https://localhost"]
)
def test_unsafe_docs_url_is_never_fetched(url):
    site = Site({})
    assert isinstance(discover(url, site.client()), NeedsSpec)
    assert site.urls == []


def test_app_name_resolved_from_apps_config():
    site = Site({})
    discover("Calendly", site.client())
    assert site.urls[0] == "https://developer.calendly.com/llms.txt"


def test_no_spec_gives_needs_spec_with_prd_message():
    result = discover(DOCS, Site({}).client())
    assert result.state == "NEEDS_SPEC"
    assert (
        result.message
        == NEEDS_SPEC_MESSAGE
        == (
            "We couldn’t find a machine-readable API description for this app. "
            "A CloudEagle engineer will take it from here."
        )
    )


def test_unknown_app_name_needs_spec():
    assert isinstance(discover("NoSuchApp", Site({}).client()), NeedsSpec)


def test_hash_is_sha256_of_bytes_and_stable():
    result = discover(DOCS, Site({f"{DOCS}/openapi.json": SPEC_BYTES}).client())
    assert result.sha256 == hashlib.sha256(SPEC_BYTES).hexdigest()
    assert spec_hash(SPEC_BYTES) == spec_hash(bytes(SPEC_BYTES))
    assert spec_hash(SPEC_BYTES) != spec_hash(SPEC_BYTES + b" ")


@pytest.mark.parametrize("body", [b"<html></html>", b"[1,2]", b"a: b", b"\x00\xff", b""])
def test_non_spec_rejected(body):
    with pytest.raises(SpecError):
        parse(body)
