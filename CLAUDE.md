# CLAUDE.md — AI Integration Builder (MVP)

## What this is
Turns an app's OpenAPI spec into a tested, read-only connector for users and usage data. The AI
writes a verified config (typed steps + declarative mappings); fixed code renders it to readable
Python that imports `ce_runtime`. Reference app: Calendly. Source of truth: the PRD.

## Repo map
- `schema.py` — standard schema · `ce_runtime/` — steps, JSONPath, mappings, paginator, errors, JSON logs
- `model/` — provider-agnostic adapter (`fake` replays recorded responses)
- `builder/` — discover, index, retrieve, shapes, extract, verify, render
- `harness/` — record, replay, assertions, fault suite (outside the sandbox)
- `proxy/`, `sandbox/` — mitmproxy addon (reverse-proxy mode); locked-down container
- `app/` — FastAPI API, orchestrator, approvals, event stream, SQLite; serves the built frontend
- `frontend/` — React + Vite + TS, Tailwind from `src/styles/tokens.css`, Framer Motion, lucide-react
- `docs/design.md` (visual rules, fidelity checklist), `docs/api.md` (API and event contract) and
  `docs/architecture.md` (how the parts fit) are binding
- `evals/`, `configs/`, `tests/` (mirrors the tree), `tickets/` (one ticket at a time)

## Commands
- Backend: `pip install -e ".[dev]"` · `ruff check . && ruff format --check .`
- Tests: `pytest -m "not docker and not live"` · `pytest -m docker` · `pytest -m live`
- Frontend: `cd frontend && npm ci` · `npm run dev` · `npm run lint` · `npm test` · `npx playwright test`
- Run all: `docker compose up`, then http://localhost:8000 · Evals: `python evals/run_evals.py --offline`

## Coding rules
- Python 3.12, type hints, Pydantic v2 at boundaries, `httpx`; model calls only via `model/adapter.py`.
- API and events follow `docs/api.md`; the frontend builds against `frontend/src/fixtures/` first.
- Frontend follows `docs/design.md` exactly: tokens only (no hex, rgb, arbitrary Tailwind values or
  default palette classes); no component kits unless restyled; icons only where they carry meaning.
- Motion 150–300 ms, ease-out, state changes only; none under `prefers-reduced-motion`.
- Every screen: designed empty, loading and error states (no bare spinners), keyboard navigable,
  visible focus, works at 1280 px.
- Admin copy lives in `frontend/src/copy/` and passes the forbidden-words test. Method, path and
  status codes appear only in Job detail or behind the "Show technical details" toggle.

## Hard rules (never break)
1. Never send anything but GET/HEAD to a vendor API. MVP: an in-process egress guard enforces GET/HEAD
   and the confirmed host; production adds network-level isolation (proxy and sandbox). Don't bypass it.
2. Tokens stay server-side: held in memory only and passed to the egress guard per job (no proxy in
   the MVP); never returned to the frontend or written to code, fixtures, SQLite, logs, events,
   traces or prompts.
3. Never send real customer records to a model. Prompts get redacted shapes only.
4. Never weaken, skip or delete a test or assertion. Visual baselines change only when the project
   owner updates them, with a commit message stating why.
5. Stay inside the current ticket's Scope; list anything else as a follow-up.
6. No new dependency unless it is named in the ticket summary you report at the end.
7. "Empty", "forbidden" and "failed" are different results. Never turn unknown into zero or no.
8. End each session with: files changed, tests added, the Done-when output, open issues.
