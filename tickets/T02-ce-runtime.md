# T02: ce_runtime engine
Day: 1
Depends on: T01
Goal: A fixed engine runs a typed-step config and mappings with cursor paging, the error ladder and structured logs, proven on a hand-written Calendly config.
PRD refs: FR12, FR13, FR17 (promoted: the brief requires logging); Reliable, Complete, Accurate; Standard schema

Scope: `ce_runtime/{client,steps,jsonpath,transforms,mappings,paginate,errors,log}.py`, `configs/calendly.handwritten.json`,
`tests/fixtures/calendly/*.json` (redacted Step 0 recordings)
Out of scope: proxy, sandbox, model calls, rendering, Link-header/offset paging

Acceptance criteria:
1. Steps run in order with `bind_as` and `path_bindings` (`uri_last_segment`). [Accurate]
2. Paginator follows `next_page` until the next-page token is empty; a repeated cursor stops the run with an error. [Complete]
3. If `next_page` is an absolute URL on the confirmed host, the paginator rewrites it to the proxy base URL; any other host raises an error and stops the run. [Secure]
4. Duplicate `source_user_id` detected; a member who is also a pending invitation is flagged. [Accurate]
5. Error ladder: 401 no retry; 403 raises with `required_scopes`; 429 waits for `X-RateLimit-Reset` within 20% of the header limit (never hardcoded); 5xx/timeout backoff with jitter, max 4, then breaker. [Reliable]
6. Unparseable response: retry, then fail. Schema-invalid record: quarantined, rest kept, count reported. Missing required field: run quarantined. [Reliable]
7. 403 on org-wide events runs the fallback step with `coverage = partial`; an empty 200 for an expected entity → `unverified`, never 0. [Complete]
8. One JSON log line per request (run_id, step, endpoint, status, records, retries, duration_ms), no token. [Transparent]
9. Paging position saved; a resumed run equals an uninterrupted one. [Reliable]

Tests (all with `httpx.MockTransport`):
- `tests/runtime/test_paginate.py` — 2–4, including a real Calendly-style `https://api.calendly.com/...&page_token=...` next_page
- `tests/runtime/test_errors.py` (5–7) · `tests/runtime/test_mappings.py` (Calendly config → expected records)
- `tests/runtime/test_resume.py` (9) · `tests/runtime/test_logging.py` (8)

Done when: `pytest tests/runtime` passes
