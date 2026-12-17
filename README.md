# AI Integration Builder (MVP)

Turns an app's OpenAPI spec into a tested, read-only connector for users and usage data.
The AI writes a verified config; fixed code renders it to readable Python. An admin approves the
plan and the results before anything is published. Reference app: Calendly.

## Setup

Needs Python 3.12 and Node 24.

```sh
python3.12 -m venv .venv && .venv/bin/pip install -e ".[dev]"
(cd frontend && npm ci && npm run build)
```

## Run the demo

```sh
cp .env.example .env    # set MODEL_PROVIDER, MODEL_NAME and the matching API key
set -a; . ./.env; set +a; .venv/bin/uvicorn --factory app.api:app_factory --port 8000
```

`cp` overwrites an existing `.env`, so skip it if you already have one.

## Deploy on Render

This repo includes a multi-stage [`Dockerfile`](Dockerfile) (builds `frontend/dist` with Node 24, then serves both the UI and API with Python 3.12 + `uvicorn`) and a [`render.yaml`](render.yaml) Blueprint. No core application code is modified.

1. Push the repository to GitHub (`.env` is gitignored and excluded by `.dockerignore`).
2. In Render, choose **New + → Blueprint** (or **New + → Web Service** with Docker runtime) and connect your GitHub repo.
3. Set the prompted secret env vars in Render:
   - `GEMINI_API_KEY` (required for live model extraction)
   - `GROQ_API_KEY` (optional fallback)
4. Deploy. Once live, share the `https://<your-service>.onrender.com` URL — `/` serves the Dashboard UI, `/connect` starts live connector builds, and `/api/jobs` is used as the health check.

> **Persistence note:** On Render's free tier, `/app/data` (SQLite) resets on redeploy or instance spin-down. To persist jobs across deploys, upgrade the service plan and attach a Render Persistent Disk mounted at `/app/data`.

Open http://localhost:8000, choose **Connect an app**, name Calendly and paste a Calendly token.
Review the plan, approve it, watch the test run, check the results and approve them.
On the progress screen, **Try to change data** shows a write being blocked.

**Backup path, no model needed.** In a second terminal, from the repo root:

```sh
set -a; . ./.env; set +a; .venv/bin/python scripts/seed_connector.py
```

This saves the hand-corrected profile (`tests/fixtures/calendly_profile.json`) as an approved
connector, marked `engineer-corrected` in the database and in Technical details. The next Calendly
build reuses it with no model call, and still needs both approvals. It fetches Calendly's public
API description; if that file changes later, run the script again.

## Checks

```sh
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/pytest -m "not live"
(cd frontend && npm run lint && npm test && npm run build)
```

## Architecture

- **Config, not code.** The model fills a typed profile (steps and declarative mappings). Fixed
  code (`builder/render.py`) turns it into Python that imports `ce_runtime`.
- **Verifier.** Every endpoint, parameter and field in the profile is checked against the spec
  before rendering (`builder/verify.py`). One repair call may fix only the failed parts.
- **Egress guard.** All vendor traffic goes through an in-process transport that allows only GET
  and HEAD to the confirmed host, and adds the token itself (`ce_runtime/egress.py`).
- **Two approvals bound to a hash.** Plan and results are each approved against the hash of config
  plus code. Any change to either invalidates the approval (`app/approvals.py`).
- **Harness and fault suite.** Checks run outside the connector: provenance, paging, counts, then
  replayed failures (500, 403, 401, 429, repeated cursor) before results are shown (`harness/`).
- **Connector reuse.** An approved connector for the same app and API description is used again
  without a model call, and runs its own test and approvals.

## Quality properties and where they are proven

| Property | Proven in | Not proven |
| --- | --- | --- |
| Secure | `tests/redteam/test_egress.py`, `tests/redteam/test_imports.py`, `tests/app/test_token_handling.py`, `tests/app/test_safety_demo.py`, `tests/builder/test_shapes.py` (canaries) | Sandbox isolation (not built) |
| Accurate | `tests/builder/test_verify.py`, `tests/builder/test_verify_records.py`, `tests/harness/test_assertions.py`, `tests/app/test_repair_flow.py` | 90% profile accuracy on a live model |
| Complete | `tests/runtime/test_paginate.py`, `tests/app/test_count_rule.py`, `tests/app/test_people_count.py`, `tests/app/test_usage_summary.py` | |
| Reliable | `tests/runtime/test_errors.py`, `tests/runtime/test_resume.py`, `tests/harness/test_faults.py`, `tests/app/test_fault_suite.py`, `tests/app/test_budget.py` | Hold on a sharp user-count drop between runs |
| Transparent | `tests/app/test_orchestrator.py`, `tests/app/test_held_reason.py`, `tests/app/test_approvals.py` | |
| Usable | `frontend/src/test/copy.test.ts`, `frontend/src/test/flow.test.tsx`, `frontend/src/test/dashboard.test.tsx` | Trial with non-technical testers |

## MVP scope and trade-offs

- No Docker or mitmproxy: the egress guard runs in-process. Production adds network isolation.
- The screens poll the job every 1.5 s; there is no event stream.
- Repair of a failed verification is limited to one call.
- The made-up API in the golden set was cut.
- A free-tier Gemini model for the MVP. Claude Sonnet 5.5 is the production choice; it has a
  configuration slot but no provider code yet.
- Dashboards (Overview, People) show labelled sample data. Only Calendly can show live figures.

## Known limitations

**Connect flow**
- The token-role check and the early key check are Calendly-only. Other apps report the role as
  unknown, and the test run is the first check of the key. Admin and owner are not distinguished.
- A job held by a data check shows only a plain held message to the admin. The failing check and
  entity are in Technical details and the trace. Jobs held by the fault suite have no trace.
- The results preview has 3 records per entity (design: 10), with no "See all".
- The plan text from the backend mislabels invitations; the screen overrides it.
- One design state promises an email that the backend never sends.
- Some job messages from the backend say "token", which the forbidden-words rule reserves for
  technical views. The copy test covers `frontend/src/copy/` only.

**Dashboards**
- To show real data they need endpoints for the app list, usage history, licences, renewals and
  prices, a people directory, per-person usage and unused seats.

**Model and evaluation**
- The fallback model is skipped for Calendly-sized requests: about 10,400 tokens against its
  8,000 limit.
- There is no eval runner, and profile accuracy has not been scored on a live model.
- No end-to-end browser tests.

## Live results

- No live run has reached `READY` yet.
- One admin run was held for review and published nothing: the model's plan read each invitation's
  ID from a field that pending invitations don't have. The verifier now rejects that mapping.
- Gemini returned 503 ("high demand") and timeouts during the week, so the rerun with that fix
  never got as far as a plan.
- The Calendly trial account returns no meetings, so live usage figures are unproven.
- The seeded connector has been saved against Calendly's live API description, but not run against
  a live account.

See `CLAUDE.md` and `docs/` for rules, API contract and design.
