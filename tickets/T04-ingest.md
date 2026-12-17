# T04: Ingest — spec discovery, index, retrieval, shapes
Day: 1
Depends on: T01
Goal: From an app name or docs URL, find, parse, hash and index the OpenAPI spec, then retrieve 3–6 relevant operations as redacted shapes.
PRD refs: FR1; User flow step 1; Safeguards (Input, Data privacy layers); Open question "OpenAPI spec retrieval"

Scope: `builder/{discover,spec_index,retrieve,shapes}.py`, `configs/apps.json` (Calendly only)
Out of scope: HTML crawling and doc labelling (DOC), apps other than Calendly and the made-up API

Acceptance criteria:
1. Discovery order: links in `llms.txt` → `/openapi.json` → `/openapi.yaml` → common paths; doc-fetch allowlist enforced. [Secure]
2. Calendly's docs URL resolves to a spec that parses; the URL that worked is recorded (closes the open question). [Complete]
3. No spec found → `NEEDS_SPEC` with the PRD's plain message. [Usable]
4. Spec hashed with SHA-256; same bytes give the same hash. [Transparent]
5. Retrieval returns the Calendly operations for current user, memberships, invitations and scheduled events (3–6 total), plus security schemes and referenced schemas. [Accurate]
6. Shapes hold field names, types and spec examples only; a canary value seeded in a recording never appears (cut order #1). [Secure]

Tests:
- `tests/builder/test_discover.py` — 1–4 with mocked HTTP
- `tests/builder/test_retrieve.py` — 5 on a saved copy of the spec
- `tests/builder/test_shapes.py` — 6

Done when: `pytest tests/builder/test_discover.py tests/builder/test_retrieve.py tests/builder/test_shapes.py` passes
