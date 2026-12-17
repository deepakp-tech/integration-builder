# Architecture — AI Integration Builder (MVP)

Status: MVP, 4-day build. Source of truth for behaviour: the PRD. Source of truth for the API and
event payloads: `docs/api.md`. Visual rules: `docs/design.md`. This file explains how the parts fit.

## 1. Summary

An admin names an app (Calendly is the reference). The system finds the app's OpenAPI spec, asks a
model for a **config** (typed steps + declarative mappings), checks that config against the spec with
deterministic code, renders it into readable Python, and tests it against the live API through an
egress guard (`ce_runtime/egress.py`).

> **Egress.** MVP: an in-process egress guard enforces GET/HEAD and the confirmed host; production adds network-level isolation (proxy and sandbox).
> Where this file describes the proxy or sandbox, that is the production design; in the MVP the
> egress guard does the proxy's work (method and host checks, token, record, replay) in process,
> and `harness/faults.py` injects faults on top of replay.
 The admin approves twice: the plan before any data is read,
and the results before production. Only complete, verified runs are published.

Design principles:
- **The AI writes a config, not code.** A config can be verified against the spec, diffed and reviewed.
  Fixed code (`ce_runtime` + renderer) does everything that must be reliable.
- **Enforcement lives in fixed code and infrastructure.** The egress guard and harness (MVP), plus the
  proxy and sandbox (production), decide what is allowed and what passed, outside anything the model
  or generated code can change. Connector code may import only `ce_runtime` and a few pure stdlib
  modules (`builder/render.py: check_imports`).
- **Unknown is never zero.** "Empty", "forbidden" and "failed" are different results everywhere.
- **Read-only.** Only GET/HEAD ever reaches a vendor.

## 2. Components

```mermaid
flowchart LR
  subgraph Browser
    UI[React UI<br/>frontend/]
  end
  subgraph App["FastAPI app (app/)"]
    API[REST + SSE API]
    ORCH[Orchestrator<br/>state machine]
    TOK[Token holder<br/>memory only]
    DB[(SQLite)]
  end
  subgraph Builder["builder/"]
    ING[Ingest<br/>discover · index · retrieve · shapes]
    EXT[Extract]
    VER[Verify]
    REN[Render]
  end
  MODEL[Model adapter<br/>model/]
  HAR[Harness<br/>record · replay · assertions · faults]
  subgraph Docker["Docker (internal network)"]
    SBX[Sandbox<br/>rendered connector + ce_runtime]
    PRX[mitmproxy addon<br/>reverse-proxy mode]
  end
  VENDOR[(Vendor API<br/>api.calendly.com)]

  UI <--> API
  API --> ORCH
  ORCH --> ING --> EXT --> VER --> REN
  EXT --> MODEL
  ORCH --> HAR --> SBX
  TOK -. per-job token .-> PRX
  SBX -- HTTP --> PRX -- HTTPS, GET/HEAD only --> VENDOR
  ORCH --> DB
  PRX -. request log + recordings .-> HAR
```

| Component | Path | Responsibility |
| --- | --- | --- |
| React UI | `frontend/` | Connect, Token, Plan approval, Progress, Results approval, Job detail. Built on fixtures from `docs/api.md`, then the real API. |
| API | `app/api.py`, `app/events.py` | REST endpoints and the SSE stream `/jobs/{id}/events`, exactly as in `docs/api.md`. |
| Orchestrator | `app/orchestrator.py`, `app/states.py` | Runs the build-job and connector-run state machines, budgets, approval gates. |
| Approvals | `app/approvals.py` | Stores both approvals bound to the config + code hash; applies the expected-count rule. |
| Token holder | `app/tokens.py` | Keeps the token in memory (or an encrypted local file) and hands it to the proxy for one job. |
| Store | `app/store.py` | SQLite: `jobs`, `steps`, `recordings`, `connectors`, `approvals`. Never holds tokens. |
| Ingest | `builder/discover.py`, `spec_index.py`, `retrieve.py`, `shapes.py` | Finds the spec (`llms.txt`, `/openapi.json`, `/openapi.yaml`, common paths), indexes and hashes it, retrieves 3–6 operations, builds redacted shapes. |
| Extract | `builder/extract.py` | One structured-output model call → profile + config. |
| Verify | `builder/verify.py` | Deterministic checks: path, method, parameters, JSONPath against the spec. Sets verified/unverified flags. |
| Render | `builder/render.py` | Config → readable Python importing `ce_runtime`; hash of config + code. |
| Model adapter | `model/adapter.py` | Provider-agnostic structured-output call; logs tokens and cost. `fake` provider replays recordings in tests. |
| ce_runtime | `ce_runtime/` | Fixed engine: step executor, JSONPath, transforms, mappings, cursor paginator, error ladder, structured JSON logs. |
| Egress guard | `ce_runtime/egress.py` | MVP: GET/HEAD only, confirmed host only, adds the token, records (scrubbed), replays; blocks are logged. |
| Harness | `harness/` | Fixed replay assertions, fault injection over replay, live record helpers. Lives outside the sandbox. |
| Proxy (production) | `proxy/addon.py` | GET/HEAD only, confirmed host only, adds and scrubs the token, records, replays, injects faults, logs every request. |
| Sandbox (production) | `sandbox/` | Runs the rendered connector: non-root, read-only filesystem, resource limits, internal network only. |

## 3. End-to-end flow

```mermaid
sequenceDiagram
  actor Admin
  participant UI
  participant API as API / Orchestrator
  participant B as Builder
  participant M as Model adapter
  participant H as Harness
  participant S as Sandbox
  participant P as Proxy
  participant V as Vendor API

  Admin->>UI: App name or docs URL
  UI->>API: create job
  API->>B: discover + index spec, retrieve 3–6 operations
  Admin->>UI: Paste token, Test connection
  UI->>API: submit token (held server-side)
  API->>P: set token for this job
  API->>P: connection test (current user, membership role)
  P->>V: GET (read-only)
  B->>M: extract (redacted shapes only)
  M-->>B: profile + config
  B->>B: verify against spec, render, hash
  API-->>UI: plain-language plan
  Admin->>UI: Approval 1 (plan)
  API->>H: record run (page size 1–2)
  H->>S: run rendered connector
  S->>P: HTTP requests
  P->>V: HTTPS GET only
  H->>H: replay assertions + fault suite
  API-->>UI: SSE: stages, requests, pages, faults
  API-->>UI: preview, raw → mapped, coverage
  Admin->>UI: expected count, Approval 2 (results)
  API->>API: bind approvals to hash, publish complete run
```

Before Approval 1 the only vendor calls are the connection test. All data-reading calls wait for it.

## 4. The config model

The model produces one JSON document that validates against `builder/profile_schema.json`:

- `base_url`, `auth` (type, required scopes), `pagination` (strategy `cursor_next_url`, next-page path,
  page-size parameter), `rate_limit` (header names, budget fraction 0.2).
- `steps[]`: `{id, method, path, params, path_bindings, paginate, extract (JSONPath), bind_as, on_403}`.
- `mappings`: per target model, `{target, source (JSONPath), transform}`. Constants need a `reason`.
- `capabilities`: `has_last_active`, `usage_is_proxy`, `coverage`.
- `checks`: written by `verify.py`, never by the model. No confidence scores are accepted.

`ce_runtime` executes the config; `render.py` turns the same config into readable Python that imports
`ce_runtime`, and the sandbox runs that Python, so what the admin can inspect is what was tested.
Same config always renders byte-identical code. Approvals bind to `sha256(config + code)`.

## 5. Runtime behaviour (`ce_runtime`)

| Situation | Behaviour |
| --- | --- |
| `next_page` absolute URL on the confirmed host | Rewritten to the proxy base URL. Any other host stops the run. |
| Next-page token empty | Paging ends. |
| Repeated cursor | Run stops with an error. |
| 401 | No retry; run → PAUSED_AUTH. |
| 403 | No retry; message names the missing permission from `required_scopes`. On org-wide data, run the fallback step and label `coverage: partial`. |
| 429 | Wait for `X-RateLimit-Reset`; stay within 20% of the limit read from headers (never hardcoded). |
| 5xx / timeout | Backoff with jitter, at most 4 retries, then circuit breaker; run → FAILED_RESUMABLE. |
| Unparseable response | Retry, then the run fails unpublished. |
| Record parses but fails the schema | Quarantine that record, keep the rest, report the count. |
| Required field missing | Treated as a vendor change; run → QUARANTINED. |
| Empty 200 for an expected entity | Entity result `unverified`, never 0. |
| Failure partway through paging | Position saved; resume gives output identical to an uninterrupted run. |
| User count drops more than 20% | Run → HELD_FOR_REVIEW. |

Every request writes one JSON log line: `run_id, step, endpoint, status, records, retries, duration_ms`.
No token ever appears in it.

## 6. State machines

```mermaid
stateDiagram-v2
  [*] --> INGESTING
  INGESTING --> NEEDS_SPEC: no spec found
  NEEDS_SPEC --> ESCALATED
  INGESTING --> PROFILING
  PROFILING --> VERIFYING
  VERIFYING --> AWAITING_PLAN_APPROVAL
  AWAITING_PLAN_APPROVAL --> TESTING: Approval 1
  AWAITING_PLAN_APPROVAL --> ESCALATED: rejected
  TESTING --> AWAITING_RESULTS_APPROVAL: checks pass
  TESTING --> FAILED: checks fail
  FAILED --> ESCALATED
  AWAITING_RESULTS_APPROVAL --> READY: Approval 2
  AWAITING_RESULTS_APPROVAL --> ESCALATED: rejected
  READY --> AWAITING_PLAN_APPROVAL: config or code changed
```

Any state can move to FAILED when a budget (steps, tokens, wall time, $1.50) is exceeded. FAILED and
NEEDS_SPEC write `trace.json`. `UNSUPPORTED_PATTERN` and the repair loop are deferred (FR4, FR9): in the
MVP an unsupported spec or a failed test goes to FAILED.

```mermaid
stateDiagram-v2
  [*] --> STARTED
  STARTED --> FETCHING
  FETCHING --> VALIDATING
  FETCHING --> PAUSED_AUTH: 401
  FETCHING --> PAUSED_PERMISSION: 403, no fallback
  FETCHING --> FAILED_RESUMABLE: 5xx/timeout after retries
  FAILED_RESUMABLE --> FETCHING: resume
  VALIDATING --> PUBLISHED: complete (coverage full or partial)
  VALIDATING --> HELD_FOR_REVIEW: drop > 20%
  VALIDATING --> QUARANTINED: required field missing
```

Every admin-visible state has a plain message and one next step (PRD, "Plain-language states").

## 7. Security boundaries

| Boundary | Enforced by | Guarantee |
| --- | --- | --- |
| Vendor writes | Egress guard (MVP); proxy (production) | Only GET/HEAD leave the system; anything else is blocked and logged. |
| Other hosts | Runtime + egress guard (MVP); proxy + sandbox (production) | Runtime refuses foreign `next_page` hosts; the proxy forwards only to the confirmed host; the sandbox has no other route out. |
| Tokens | Token holder + proxy | Token stays in server memory (or an encrypted local file), is set on the proxy per job, and is never returned to the frontend or written to SQLite, events, traces, logs, recordings or prompts. Tests scan all of them. |
| Customer data to models | Ingest shapes + adapter | Prompts carry only spec-derived field names, types and examples; the adapter refuses prompts containing auth headers; a canary scan checks recordings never leak into prompts. |
| Generated code | Import allowlist (MVP); sandbox (production) | Non-root, read-only filesystem, CPU/memory/time limits, no runtime installs, cannot write to `harness/` or recordings. |
| Test integrity | Harness | Assertions and the fault suite run outside the sandbox; the proxy log is the source of truth for provenance, pagination and counts. |
| Approvals | Approvals store | Bound to `sha256(config + code)`; any change requires re-approval. |

Prompt-injection defence rests on these limits, not on prompt wording: the model has no network tools,
and its output is a config that is verified before anything runs.

## 8. Data and storage

- **SQLite** (`app/store.py`): jobs and their states, step log, approvals (hash, expected count,
  acknowledgment text), connector versions, recording index.
- **Recordings**: redacted request/response pairs on disk (emails, names and IDs aliased), written by
  the egress guard in record mode, read by the harness.
- **Published dataset**: `User` and `UsageMetric` records (see `schema.py`) plus `RunMetadata`
  (`token_role`, `coverage`, `entity_results`, `connector_version`). Every record carries `Provenance`.
- **Calendly specifics**: members and pending invitations are separate entities, never merged; usage
  is scheduled events per host per day with `is_proxy = true`; `has_last_active = false`.

## 9. API and events

`docs/api.md` is authoritative; T07 has a contract test against it. Shape of the surface:

- REST: create job · submit token · test connection · get job · get plan · approve plan · get results
  preview · approve results (with hash and expected count) · get job detail · download trace.
- SSE `/jobs/{id}/events`: `stage` (pipeline), `request` (allowed/blocked, plain reason, plus
  method/path/status for the "Show technical details" toggle), `page` (pages and records per entity),
  `fault` (fault-suite case result), `state` (admin-visible state change), `error`.
- Events never carry tokens or record values.

## 10. Model layer

- All calls go through `model/adapter.py`: provider, model, structured-output call, token and cost log.
- MVP: the best available free model, chosen on Day 1 (placeholder in the PRD). Production: Claude
  Sonnet 5.5. Switching is a configuration change.
- Tests use the `fake` provider (recorded responses keyed by prompt hash). Live accuracy is measured
  separately (`pytest -m live`, `run_evals.py --live`).

## 11. Testing strategy

| Layer | Tooling | What it proves |
| --- | --- | --- |
| Unit | pytest + `httpx.MockTransport` | Runtime behaviour table (section 5), schema rules, verifiers. |
| Contract | pytest | API routes and models match `docs/api.md`; required doc sections exist. |
| Replay | harness | Provenance, pagination completeness, counts, entity results on recorded runs. |
| Fault suite | harness (`FaultTransport` over replay) | Each row of section 5 under injected faults. |
| Red team | pytest (`tests/redteam`) | Writes, other hosts, off-host redirects and lookalikes are blocked and logged; the token never leaks; forbidden imports are rejected. Sandbox checks are production. |
| Frontend | Vitest + RTL, Playwright | Components on fixtures, keyboard flow, designed states, visual baselines (maxDiffPixelRatio 0.01, masked dynamic regions). |
| Evals | `evals/run_evals.py` | Golden set (Calendly + made-up API): accuracy, pass rates, cost, time; live and replayed results reported separately. |

## 12. Deployment (MVP)

MVP: no proxy or sandbox containers; the egress guard runs in process. Production design:
`docker compose up` builds and starts three services: `app` (FastAPI serving the built React app on
port 8000), `proxy` (mitmproxy addon) and `sandbox` (started per test run). The sandbox and proxy share
an internal network; only the proxy can reach the internet.

## 13. Deferred

Repair loop (FR9; a 1-attempt version is the first use of spare time), `unsupported_pattern` routing
(FR4), custom code slot (FR6), targeted questions (FR16), spec-generated token instructions (FR18 full),
mapping reasons (FR20), free model vs Sonnet comparison (FR22), and every [DOC] roadmap item in the PRD.
