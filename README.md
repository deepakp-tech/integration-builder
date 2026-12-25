# AI Integration Builder (`SaaS Manager`)

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-REST%20API-009688?logo=fastapi&logoColor=white)](app/api.py)
[![React 19 + TS](https://img.shields.io/badge/React%2019-TypeScript%20%2B%20Vite-1F5F8B?logo=react&logoColor=white)](frontend/package.json)
[![Backend Tests](https://img.shields.io/badge/pytest-575%20passing-2E7D4F)](tests/)
[![Frontend Tests](https://img.shields.io/badge/vitest-112%20passing-2E7D4F)](frontend/src/test/)
[![Read-Only Guard](https://img.shields.io/badge/Egress-GET%20%2F%20HEAD%20Only-1A2230)](ce_runtime/egress.py)
[![Deploy on Render](https://img.shields.io/badge/Deploy-Render%20Docker-46E3B7?logo=render&logoColor=1A2230)](render.yaml)

**Turn any SaaS OpenAPI specification into a verified, read-only Python connector—without letting an LLM touch production credentials, user PII, or arbitrary code execution.**

The admin names an app (reference integration: **Calendly**), supplies a read-only personal access token, and approves the integration twice: once on a **plain-language read plan** before any vendor data is fetched, and once on **live test results** validated by a deterministic fault suite.

---

## Try It Without a Calendly Key

You can try the full flow in about two minutes without a Calendly key: sign in as Priya and choose **Try a sample run**. To test it live, choose **Connect a real Calendly account** and use your own key. A test account is best, because the demo workspace is shared.

| Invented | Real |
| --- | --- |
| Calendly's answers: 24 members, 2 pending invitations, and meetings for 18 active people ([`app/sample_calendly.py`](app/sample_calendly.py)) | Calendly's published API description, and the AI step that writes the plan from it |
| The key: the server uses a stand-in that opens nothing, and refuses a real one on a sample run | The plan check, both approvals and the expected-count check |
| | The read-only guard every request passes through, the connection test, the test run and the 5 fault tests |

If the AI service is busy, a sample run uses the hand-checked Calendly plan and says so, as a real one does. A sample run is labelled "Sample run" wherever it appears, never "Live", and its connector is never reused by a real connection. It is offered only when `DEMO_ACCESS=true`.

---

## Why This Architecture?

| Design Principle | Implementation | Why It Matters |
| --- | --- | --- |
| **Config, not freeform code** | [`builder/extract.py`](builder/extract.py) → [`builder/render.py`](builder/render.py) | The LLM only outputs a strict JSON profile (`builder/profile_schema.json`). Fixed, AST-checked template code generates deterministic Python backed by [`ce_runtime/`](ce_runtime/). |
| **Zero-trust spec verification** | [`builder/verify.py`](builder/verify.py) + [`builder/repair.py`](builder/repair.py) | Every path, HTTP method, query/path parameter, JSONPath, and enum mapping is deterministically verified against the OpenAPI spec before rendering. |
| **In-process egress guard** | [`ce_runtime/egress.py`](ce_runtime/egress.py) | Only `GET`/`HEAD` requests to the confirmed `https://` origin pass. Redirects off-host, `POST`/`PUT`/`DELETE`, and foreign hosts raise `EgressBlocked`. |
| **Secrets never leave memory** | [`app/tokens.py`](app/tokens.py) + [`model/adapter.py`](model/adapter.py) | `TokenStore` keeps tokens in process memory only (`_Secret`); SQLite, logs, traces, recordings, and LLM prompts contain zero tokens or PII. |
| **Unknown is never zero** | [`schema.py`](schema.py) + [`app/approvals.py`](app/approvals.py) | `403` (`forbidden`), `200` empty (`unverified`), and errors (`failed`) stay distinct; `null` counts never collapse to `0`. |

---

## System Architecture

### High-Level Component Map

```mermaid
flowchart LR
  subgraph Client["Browser (React 19 + Tailwind + Framer Motion)"]
    UI["SaaS Manager UI (frontend/)"]
  end

  subgraph Server["FastAPI Backend (app/)"]
    API["REST API + Static SPA (app/api.py, app/ui.py)"]
    ORCH["Orchestrator & State Machine (app/orchestrator.py, app/states.py)"]
    APR["Hash-Bound Approvals & Count Rule (app/approvals.py)"]
    TOK["In-Memory TokenStore (app/tokens.py)"]
    DB[("SQLite Store (app/store.py)")]
  end

  subgraph Pipeline["Connector Compiler (builder/)"]
    ING["Ingest: discover · spec_index · retrieve · shapes"]
    EXT["Extract & Scoped Schema Repair (builder/extract.py)"]
    VER["Deterministic Spec Verifier (builder/verify.py)"]
    REN["Deterministic Renderer + AST Check (builder/render.py)"]
  end

  subgraph LLM["Model Layer (model/)"]
    ADP["Structured Adapter (model/adapter.py)"]
    PROV["Providers: Gemini 3 · Groq · Fake"]
  end

  subgraph Execution["Runtime & Verification Harness"]
    HAR["Test Harness & 5-Case Fault Suite (harness/)"]
    RT["Fixed Connector Engine (ce_runtime/)"]
    EGR["Read-Only Egress Guard (ce_runtime/egress.py)"]
  end

  VENDOR[("External SaaS API (https://api.calendly.com)")]

  UI <-->|"/api/* + /"| API
  API --> ORCH
  ORCH --> APR
  ORCH --> DB
  ORCH --> ING --> EXT --> VER --> REN
  EXT <-->|"Redacted shapes only"| ADP
  ADP <--> PROV
  ORCH --> HAR
  HAR --> RT --> EGR
  TOK -.->|"Injects Bearer header per request"| EGR
  EGR -->|"HTTPS GET/HEAD only"| VENDOR
```

### Build-Job State Machine

```mermaid
stateDiagram-v2
  [*] --> NEW
  NEW --> INGESTING: POST /api/jobs
  INGESTING --> NEEDS_SPEC: No OpenAPI spec found
  INGESTING --> PROFILING: Spec indexed & hashed
  PROFILING --> VERIFYING: Profile extracted (or reused)
  PROFILING --> FAILED: Budget or extraction error
  VERIFYING --> AWAITING_PLAN_APPROVAL: Spec checks passed & rendered
  VERIFYING --> NEEDS_REVIEW: Failed verification after 1 repair
  AWAITING_PLAN_APPROVAL --> TESTING: Approval 1 (hash-bound)
  AWAITING_PLAN_APPROVAL --> FAILED: Rejected
  TESTING --> AWAITING_RESULTS_APPROVAL: Harness + 5-case fault suite passed
  TESTING --> PAUSED_AUTH: 401 rejected key
  TESTING --> PAUSED_PERMISSION: Required read 403
  TESTING --> HELD_FOR_REVIEW: Data or fault check failed
  TESTING --> FAILED: Test error or budget exceeded
  PAUSED_AUTH --> TESTING: New key submitted
  PAUSED_PERMISSION --> TESTING: New key submitted
  AWAITING_RESULTS_APPROVAL --> READY: Approval 2 + expected-count check
  AWAITING_RESULTS_APPROVAL --> FAILED: Rejected
```

### End-to-End Two-Approval Flow

```mermaid
sequenceDiagram
  actor Admin
  participant UI as React UI
  participant API as Orchestrator (app/)
  participant B as Builder (builder/)
  participant M as Model Adapter (model/)
  participant E as Egress Guard (ce_runtime/)
  participant V as Vendor API

  Admin->>UI: Enter app name ("Calendly")
  UI->>API: POST /api/jobs
  API->>B: discover + index spec + build redacted shapes
  B->>M: structured-output extract (shapes + schema only)
  M-->>B: Connector profile JSON
  B->>B: verify against spec + render Python + SHA-256 hash
  API-->>UI: AWAITING_PLAN_APPROVAL

  Admin->>UI: Paste key + Test connection
  UI->>API: POST /api/jobs/{id}/token (in-memory only)
  UI->>API: POST /api/jobs/{id}/connection-test
  API->>E: GET /users/me + membership role
  E->>V: HTTPS GET (Bearer injected by guard)
  V-->>E: 200 OK (admin or user)
  API-->>UI: Role + plain-language plan

  Admin->>UI: Approval 1 (bound to config + code hash)
  UI->>API: POST /api/jobs/{id}/approvals/plan
  API->>E: Run connector (page size 1-2, record mode)
  E->>V: HTTPS GET only (scrubbed recordings saved)
  API->>E: Replay recordings through 5-case fault suite
  API-->>UI: AWAITING_RESULTS_APPROVAL

  Admin->>UI: Review raw -> mapped preview + expected count
  UI->>API: POST /api/jobs/{id}/approvals/results
  API-->>UI: READY (connector published for reuse)
```

---

## Core Modules & Responsibilities

<details>
<summary><strong>1. Orchestrator, State Machine & REST API (<code>app/</code>)</strong></summary>

| File | Responsibility |
| --- | --- |
| [`app/api.py`](app/api.py) | FastAPI factory (`app_factory`) serving `/api/*` endpoints per [`docs/api.md`](docs/api.md) and mounting the built SPA. Long-running stages execute via `BackgroundTasks` while clients poll `GET /api/jobs/{id}`. |
| [`app/orchestrator.py`](app/orchestrator.py) | Coordinates `ingest → extract → verify → render → test → publish`, enforces cost/step/token/wall-time budgets, writes escalation traces (`GET /api/jobs/{id}/trace`), and reuses approved connectors on matching `(app_id, spec_hash)`. |
| [`app/states.py`](app/states.py) | Explicit `JobState` transition table; illegal transitions raise `IllegalTransition` (`409 invalid_transition`). |
| [`app/approvals.py`](app/approvals.py) | Hash-bound `plan` and `results` approvals + FR10 expected-count rule: flags a mismatch when `|actual - expected| > max(20% of expected, 5)`. |
| [`app/tokens.py`](app/tokens.py) | Thread-safe in-memory `TokenStore` wrapping raw keys in `_Secret` so `repr()` never leaks secrets. |
| [`app/sample_calendly.py`](app/sample_calendly.py) | The invented Calendly account behind a sample run. It answers inside the egress guard, in place of the network. |
| [`app/store.py`](app/store.py) | SQLite schema (`jobs`, `steps`, `recordings`, `connectors`, `approvals`) with **no token column**. |
| [`app/connection.py`](app/connection.py) | Pre-approval connection tester (`GET /users/me` + membership lookup for Calendly admin/user role detection; capped at 5 tests/job). |
| [`app/people.py`](app/people.py) & [`app/hold.py`](app/hold.py) | Derives distinct member/invitation counts, usage proxy summaries, and data-integrity hold checks before surfacing results. |
| [`app/ui.py`](app/ui.py) | Serves [`frontend/dist`](frontend/dist/) at `/` with client-side SPA fallback while keeping `/api/*` isolated. |

</details>

<details>
<summary><strong>2. Spec Compiler & Deterministic Renderer (<code>builder/</code>)</strong></summary>

| File | Responsibility |
| --- | --- |
| [`builder/discover.py`](builder/discover.py) | Discovers OpenAPI 3.x / Swagger 2 specs from `llms.txt`, `/openapi.json`, `/openapi.yaml`, and common doc paths on HTTPS allowlisted hosts (`stoplight.io`, `readme.io`, `redocly.com`, etc.). |
| [`builder/spec_index.py`](builder/spec_index.py) | Parses JSON/YAML specs, resolves `$ref` pointers, indexes `GET` operations, and computes SHA-256 spec hashes. |
| [`builder/retrieve.py`](builder/retrieve.py) | Selects 3–6 relevant operations (`current_user`, `members`, `invitations`, `usage`) plus declared security schemes. |
| [`builder/shapes.py`](builder/shapes.py) | Extracts redacted schema shapes (field names, types, spec examples only—no prose, no secret examples). |
| [`builder/extract.py`](builder/extract.py) | Calls `complete_structured` against [`builder/profile_schema.json`](builder/profile_schema.json), verifies output, and performs up to `2` scoped schema-repair retries (`_repair_schema`) when conditional `if/then/else` fields (e.g., `source`, `capabilities`) are omitted. |
| [`builder/verify.py`](builder/verify.py) | Deterministic verifier checking paths, parameters, path bindings, required-field guarantees on every record, JSONPaths, and enum mappings. |
| [`builder/render.py`](builder/render.py) | Deterministically renders a verified profile into readable Python importing `ce_runtime`, computes the canonical `sha256` hash of `config + code`, and AST-enforces `ALLOWED_IMPORTS` + `FORBIDDEN_CALLS`. |

</details>

<details>
<summary><strong>3. Connector Runtime, Safety Layer & Fault Harness (<code>ce_runtime/</code>, <code>harness/</code>, <code>model/</code>)</strong></summary>

| File | Responsibility |
| --- | --- |
| [`ce_runtime/egress.py`](ce_runtime/egress.py) | `EgressTransport` (`live`, `record`, `replay`): enforces `GET`/`HEAD` and confirmed origin, checks redirects, injects `Bearer` header internally, and scrubs tokens from saved exchanges and errors. |
| [`ce_runtime/steps.py`](ce_runtime/steps.py) & [`ce_runtime/paginate.py`](ce_runtime/paginate.py) | Step runner (`bind_as`, `on_403` fallback/partial coverage) and cursor paginator (`cursor_next_url`) with off-host and repeated-cursor protection. |
| [`ce_runtime/errors.py`](ce_runtime/errors.py) | Retry ladder (`429` reset-header backoff, `5xx` exponential backoff with jitter, circuit breaker). |
| [`ce_runtime/mappings.py`](ce_runtime/mappings.py) & [`ce_runtime/transforms.py`](ce_runtime/transforms.py) | Evaluates declarative JSONPath + value maps into strict Pydantic models (`User`, `UsageMetric`, `Provenance` in [`schema.py`](schema.py)). |
| [`harness/suite.py`](harness/suite.py) & [`harness/faults.py`](harness/faults.py) | Replays scrubbed recordings (zero network calls) through 5 injected fault cases: `server_error_mid_page` (`500`), `forbidden` (`403`), `token_rejected` (`401`), `rate_limited` (`429`), and `repeated_cursor`. |
| [`model/adapter.py`](model/adapter.py) | Provider-agnostic structured output adapter (`gemini`, `groq`, `fake`), secret-in-prompt guard, token/cost logging, and automatic fallback when prompt size fits the fallback limit. |
| [`model/providers/gemini.py`](model/providers/gemini.py) | Gemini REST provider (JSON mode; the prompt carries the schema and the adapter checks every answer against it); omits `temperature=0` on Gemini 3 models and sets `thinkingConfig.thinkingLevel` (`minimal` on `lite`, `low` on full) to prevent `MAX_TOKENS` truncation. |

</details>

<details>
<summary><strong>4. Frontend Application (<code>frontend/</code>)</strong></summary>

Built with React 19, TypeScript, Vite, Tailwind CSS (custom design tokens in [`frontend/src/styles/tokens.css`](frontend/src/styles/tokens.css)), and reduced-motion-safe Framer Motion animations:

| Route | Component | Data Source | Purpose |
| --- | --- | --- | --- |
| `/` | [`Overview.tsx`](frontend/src/screens/Overview.tsx) | Sample + Live Calendly | **Dashboard**: KPI strip, active-people trend, app-status donut, attention queue, compact summary cards (`/savings`, `/renewals`, `/integrations`), searchable/filterable apps table, and app drawer. |
| `/savings` | [`SavingsPage.tsx`](frontend/src/screens/SavingsPage.tsx) | Sample + Live Calendly | Full-width unused-seat savings opportunities with per-app people review drawer (`Sample` banner). |
| `/renewals` | [`RenewalsPage.tsx`](frontend/src/screens/RenewalsPage.tsx) | Sample | Full-width 90-day renewals timeline + sortable upcoming renewals table (`Sample` banner). |
| `/people`, `/people/:id` | [`Person.tsx`](frontend/src/screens/Person.tsx) | Sample | People directory, 30-day activity heatmap, and inactive-everywhere flags (`Sample` banner). |
| `/integrations` | [`Integrations.tsx`](frontend/src/screens/Integrations.tsx) | **Real `GET /api/jobs` only** | Live list of all build jobs & connectors: plain-language status, `AI-generated` vs `Engineer-corrected` source, last run, results & `Technical details` links. Never shows the sample portfolio; a sample run is listed as `Sample run`. |
| `/connect`, `/jobs/:id/*` | [`Connect.tsx`](frontend/src/screens/Connect.tsx), [`Plan.tsx`](frontend/src/screens/Plan.tsx), [`Progress.tsx`](frontend/src/screens/Progress.tsx), [`Results.tsx`](frontend/src/screens/Results.tsx), [`Detail.tsx`](frontend/src/screens/Detail.tsx) | **Real API only** | Guided token setup, connection role check, Plan approval, live safety demo (`Try to change data`), 5-case stress test board, Results approval with expected-count check, and engineer trace/code inspection. |

</details>

---

## Quickstart (Local Development)

**Prerequisites:** Python `3.12+` and Node `24+`.

### 1. Install dependencies & build the UI

```sh
python3.12 -m venv .venv
.venv/bin/pip install -e ".[dev]"
(cd frontend && npm ci && npm run build)
```

### 2. Configure environment variables

```sh
cp .env.example .env
```

Edit `.env` (keep values **unquoted** if deploying or passing to Docker):
- `MODEL_PROVIDER=gemini`
- `MODEL_NAME=gemini-3.5-flash-lite`
- `GEMINI_API_KEY=<your Google AI Studio key>`
- `DATABASE_URL=sqlite:///./data/builder.db`
- `NORTHWIND_PASSWORD`, `MEI_PASSWORD` and `ALDER_PASSWORD` (12+ characters each): password sign-in for the demo accounts below. An account without a password can't sign in with one.
- `DEMO_ACCESS=true` (optional, off by default): adds one-click sign-in for the demo accounts, no password needed, and the sample run. Anyone who can open the site can then use it, so set it only for a public demo.

| Demo account | Customer | Role | Sees |
| --- | --- | --- | --- |
| `priya@northwind.example` | Northwind | Admin | Everything, for Northwind only |
| `mei@example.com` | Northwind | Employee | Only "My usage"; the server refuses every job request |
| `tom@alderhealth.example` | Alder Health | Admin | Everything, for Alder Health only |

> **Prototype limit:** the sample people and usage data are loaded in the browser, for employees too; the "My usage" page only shows Mei's part. In production the server would send an employee only their own records.

### 3. Run the application

```sh
set -a; . ./.env; set +a
.venv/bin/uvicorn --factory app.api:app_factory --port 8000
```

Open **`http://localhost:8000`** (`http://localhost:8000/connect` for the build wizard, `http://localhost:8000/docs` for Swagger UI, and `⌘K`/`Ctrl+K` for the command palette).

> **Backup path (no LLM call needed):** If an upstream model hits `503` high demand, seed the verified Calendly profile into your local DB once:
> ```sh
> set -a; . ./.env; set +a
> .venv/bin/python scripts/seed_connector.py
> ```
> This marks the connector `engineer-corrected` and reuses it on the next Calendly build—still enforcing connection testing, Plan approval, live test run, fault suite, and Results approval.

---

## Verification & Quality Suite

Every security invariant, contract, and UI rule is verified by automated tests:

```sh
# Backend lint, formatting & unit/integration/red-team tests (575 passed)
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/pytest -m "not live and not docker"

# Frontend lint, typecheck, unit/copy/route tests (112 passed) & production build
(cd frontend && npm run lint && npm test && npm run build)
```

| Property | Where Proven |
| --- | --- |
| **Security & Token Isolation** | [`tests/redteam/test_egress.py`](tests/redteam/test_egress.py), [`tests/redteam/test_imports.py`](tests/redteam/test_imports.py), [`tests/app/test_token_handling.py`](tests/app/test_token_handling.py), [`tests/app/test_safety_demo.py`](tests/app/test_safety_demo.py), [`tests/builder/test_shapes.py`](tests/builder/test_shapes.py) |
| **Spec Verification & Repair** | [`tests/builder/test_verify.py`](tests/builder/test_verify.py), [`tests/builder/test_extract.py`](tests/builder/test_extract.py), [`tests/builder/test_repair.py`](tests/builder/test_repair.py), [`tests/app/test_repair_flow.py`](tests/app/test_repair_flow.py) |
| **Pagination & Completeness** | [`tests/runtime/test_paginate.py`](tests/runtime/test_paginate.py), [`tests/app/test_count_rule.py`](tests/app/test_count_rule.py), [`tests/app/test_people_count.py`](tests/app/test_people_count.py) |
| **Fault Resilience** | [`tests/runtime/test_errors.py`](tests/runtime/test_errors.py), [`tests/runtime/test_resume.py`](tests/runtime/test_resume.py), [`tests/harness/test_faults.py`](tests/harness/test_faults.py), [`tests/app/test_fault_suite.py`](tests/app/test_fault_suite.py) |
| **UI Copy & Sample Isolation** | [`frontend/src/test/copy.test.ts`](frontend/src/test/copy.test.ts), [`frontend/src/test/dashboard.test.tsx`](frontend/src/test/dashboard.test.tsx), [`frontend/src/test/flow.test.tsx`](frontend/src/test/flow.test.tsx), [`frontend/src/test/foundation.test.tsx`](frontend/src/test/foundation.test.tsx) |

---

## Deploy on Render

This repository includes a multi-stage [`Dockerfile`](Dockerfile) (Node 24 frontend build + Python 3.12 runtime) and a [`render.yaml`](render.yaml) Blueprint that runs the entire app as a single web service.

1. Push your repository to GitHub (`.env` is ignored by [`.gitignore`](.gitignore) and [`.dockerignore`](.dockerignore)).
2. In Render, choose **New + → Blueprint**, connect the repo, and set your unquoted secret env vars:
   - `GEMINI_API_KEY` (required for live AI extraction)
   - `GROQ_API_KEY` (optional fallback)
   - `NORTHWIND_PASSWORD`, `MEI_PASSWORD`, `ALDER_PASSWORD` (password sign-in; optional while demo access is on)
   - `DEMO_ACCESS` is already set to `"true"` in [`render.yaml`](render.yaml), so visitors can sign in with one click and start builds that use your model key. Remove it to require passwords.
3. Deploy and share `https://<your-service>.onrender.com`. Render health-checks `/api/health`, serves the React SPA at `/`, and serves `/api/*` from the same single-worker process.

> **Persistence & scaling note:** `TokenStore` holds keys in process memory and `app/store.py` uses local SQLite. Keep a single worker (`--workers 1`), and attach a Render Persistent Disk at `/app/data` if you upgrade beyond the free tier and want job history persisted across redeploys.

---

## Repository Structure

```text
├── app/                # FastAPI server, orchestrator state machine, approvals, SQLite store, TokenStore, SPA mount
├── builder/            # OpenAPI discovery, spec indexing, retrieval, shape redaction, extraction, verifier, renderer
├── ce_runtime/         # Fixed connector runtime: read-only EgressTransport, paginator, retry ladder, mappings
├── harness/            # Replay assertions and 5-case fault injection suite
├── model/              # Provider-agnostic LLM adapter (Gemini 3, Groq, Fake replay provider)
├── frontend/           # React 19 + TypeScript + Vite + Tailwind + Framer Motion UI and Vitest suite
├── configs/            # Known app doc entrypoints (apps.json)
├── scripts/            # seed_connector.py (offline backup profile) & smoke_live.py (live E2E check)
├── evals/              # Model accuracy log and second-app generality evaluation (Clerk)
├── docs/               # PRD, API & event contract, architecture notes, design tokens
├── tests/              # 575 backend unit, contract, harness, and red-team tests
├── Dockerfile          # Multi-stage Node 24 + Python 3.12 production container
└── render.yaml         # Render Blueprint configuration
```

---

## Generality & Known Limitations

- **Second-app generality check ([`evals/second_app.md`](evals/second_app.md)):** Tested `discover → extract → verify` (zero vendor calls) against **Clerk** (`https://clerk.com/openapi.json`). The pipeline discovered the spec, selected operations, ran `gemini/gemini-3.5-flash-lite`, and cleanly returned `unsupported_pattern` because Clerk uses `limit`/`offset` and `starting_after` cursor IDs rather than `cursor_next_url`, and lacks a `/users/me` step for path bindings.
- **Egress & sandboxing:** In the MVP, `EgressTransport` enforces read-only origin isolation in-process; production deployments pair this with container/network-level proxy isolation (`mitmproxy` reverse proxy + read-only container).
- **Fallback prompt budget:** `GroqProvider` enforces an `8,000`-token free-tier ceiling (`FALLBACK_MAX_REQUEST_TOKENS` overrides), so ~`10,400`-token Calendly slices skip Groq fallback.
- **Sample vs. live data:** `Dashboard`, `Savings`, `Renewals`, and `People` display labelled synthetic portfolio figures alongside live Calendly usage when connected; `Integrations` and the `/connect` flow never import the sample portfolio. The one invented source they can show is a sample run, always labelled; a real Calendly connection takes its place on the dashboards.
