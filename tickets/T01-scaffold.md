# T01: Scaffold, schema, adapter, contracts and design files
Day: 1
Depends on: none (input: Figma styles)
Goal: A lint-clean, tested repo with the standard schema, profile schema, SQLite store, model adapter, API contract and design files.
PRD refs: Standard schema; FR21 (minimal, promoted); Model choice and cost (MVP model)

Scope: `pyproject.toml` (ruff; pytest markers `docker`, `live`), `CLAUDE.md`, `.env.example`, `schema.py`, `builder/profile_schema.json`,
`model/adapter.py`, `model/providers/{fake,free}.py`, `app/store.py`, `docs/api.md`, `docs/design.md`, `frontend/src/styles/tokens.css`
Out of scope: React app, Docker, vendor HTTP, Anthropic provider (config slot only).
Safety valve (PLAN.md, Day 1 cut order): only if T01 runs long, criteria 7–8, `docs/design.md`, `tokens.css` and `tests/test_design_files.py` move to the start of T08. `docs/api.md` always stays here.

Acceptance criteria:
1. Schema: UTC timestamps, timezone-less ones rejected, email lowercased, URIs → stable IDs; `RunMetadata` requires token_role, coverage, entity_results. [Accurate] [Transparent]
2. Adapter: `complete_structured(prompt, json_schema) -> (obj, Usage)`; provider and model from env; every call logs tokens and cost (0 on the free tier). [Transparent]
3. `fake` replays recorded responses by prompt hash; the adapter refuses prompts holding a bearer token or `Authorization` header. [Reliable] [Secure]
4. Live smoke test: the free model returns schema-valid JSON for a toy schema; result noted in the summary. [Accurate]
5. Store creates `jobs`, `steps`, `recordings`, `connectors`, `approvals` tables idempotently. [Reliable]
6. `docs/api.md` defines every endpoint the frontend uses (request and response JSON), the SSE event types and payloads, and error shapes. [Transparent]
7. `docs/design.md` has Visual direction, Tokens, Banned defaults, Screen layouts, Motion, States, and a Fidelity checklist: layout structure matches the frame, only tokens used, type sizes match, spacing within ±4 px, empty/loading/error states designed, focus visible. [Usable]
8. `tokens.css` defines colour, type, spacing, radius, shadow, focus ring and motion (150–300 ms, ease-out) from the Figma styles. [Usable]

Tests:
- `tests/test_schema.py` (1) · `tests/test_adapter.py` (2–4) · `tests/test_store.py` (5)
- `tests/test_contracts.py` — 6: `docs/api.md` exists and lists the required endpoint set T07 implements
- `tests/test_design_files.py` — 7–8: required sections, every fidelity-checklist item and variable group present

Done when: `ruff check . && pytest -m "not live" tests/test_schema.py tests/test_adapter.py tests/test_store.py tests/test_contracts.py tests/test_design_files.py` passes
