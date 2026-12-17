You are a senior frontend engineer and product designer. Build the React frontend for this repo so it matches the design handoff and runs against the existing backend. Time and tokens are limited: build the connect flow first, then the dashboards.

## Sources (read only these, in this order)
1. `CLAUDE.md` (repo rules; they win over this prompt)
2. `docs/design/README.md` (screen map, routes, rules)
3. `docs/design/tokens.css` (all tokens and component classes)
4. `docs/api.md`, then list the backend's implemented routes with one grep. Don't read other backend code.
5. `docs/design/screens/<Screen>.dc.html`: open ONLY the file for the screen you are building, when you build it. Never read them all up front.

## Stack
React + Vite + TypeScript, Tailwind themed from `tokens.css` variables (default palette removed), React Router, Framer Motion for the seal and stage changes, lucide-react only where an icon carries meaning, fonts self-hosted via @fontsource (Public Sans, IBM Plex Mono). No component kits, no chart library (charts are small hand-written SVG components). Vitest + Testing Library. FastAPI serves the built files (`npm run build` output), so setup stays two commands.

## Scope decisions (already made)
- Connect flow (Connect, Plan, Progress, Results, Job detail) runs on the REAL API only. Never show sample data there.
- Progress uses POLLING, not SSE: `GET /api/jobs/{id}` every 1.5 s until a stop or approval state. The backend has no event stream.
- Dashboards (Overview `/`, Person `/people/:id`) use SYNTHETIC data, because the backend has no portfolio data yet. Rules:
  - Synthetic data lives in `frontend/src/sample/portfolio.ts`, matches the reference files' sample data, and uses obviously fictional people (example.com emails, invented names).
  - Every dashboard screen shows a persistent banner: "Sample data: shows how CloudEagle presents usage once apps are connected." Each synthetic app row has a "Sample" badge. The banner and badges cannot be hidden.
  - Calendly is the exception: if a READY Calendly job exists (`GET /api/jobs`, then `GET /api/jobs/{id}/results`), its row uses the real member count, coverage and usage estimate, with a "Live" badge, and replaces the sample Calendly row. If none exists, show Calendly as "Connect to see live data", never sample numbers.
  - "No data yet" (not connected) is never shown as zero or "unused". Estimates keep their "estimate" label.
- Sidebar: Overview, People, "Connect an app", and the current job. Attention count comes from the synthetic data plus any held or paused live job.

## Phase 0: plan, then stop
Reply with a plan of at most 20 lines: routes, shared components, the API endpoint each screen calls, and any data a screen needs that the API lacks. Do not write code. Wait for my approval.

## Phase 1: foundation
Port `tokens.css` unchanged to `frontend/src/styles/`. Tailwind config from its variables, app shell, router, typed API client from `docs/api.md`. Shared components: Button, Badge, Banner, Field, DataTable, ConnectionLine, Skeleton, SealedApproval, StateMessage, Sidebar, FlowHeader. A dev-only `/dev/states` page from `States.dc.html`. Use `DesignSystem.dc.html` for component states (hover, focus, pressed, disabled, busy, invalid).

## Phase 2: connect flow (wired to the real API)
1. Connect (`/connect`), from `Connect.dc.html`, with one addition before the key steps: a short "Which app?" field (app name or docs link, prefilled "Calendly") that calls `POST /api/jobs`. Then submit key → `POST /api/jobs/{id}/token`, Test connection → `POST /api/jobs/{id}/connection-test`, with every state in the reference (busy, owner, regular user, rejected, empty key, locked Continue).
2. Plan (`/jobs/:id/plan`) → `GET .../plan`, approve with the seal → `POST .../approvals/plan`; send to engineer with Undo.
3. Progress (`/jobs/:id/progress`): live activity in plain words with "Show technical details", read-so-far counters, stress-test board from the job's `faults` field, done banner. Paused, held, failed and needs-spec states use the exact copy from `States.dc.html`, each with one next step.
4. Results (`/jobs/:id/results`) → `GET .../results`: members and pending invitations shown separately, up to 10-person preview, raw → mapped table with source highlight, partial-coverage banner, "estimate" label on usage, expected-count input (number, range or "not sure") with acknowledgment on mismatch, approve with the seal → `POST .../approvals/results`.
5. Job detail (`/jobs/:id/detail`), no reference file: reuse existing components and tokens. Shows profile, rendered code, step log, verification checks, tokens used, cost, and a trace download (`GET .../detail`, `GET .../trace`). Linked as "Technical details" from Plan, Progress and Results. Method, path and status codes appear only here and behind "Show technical details".

## Phase 3: dashboards (synthetic data)
Overview (`Main.dc.html`) and Person (`Person.dc.html`), with LineChart, Donut, BarList and ActivityCalendar components. Each chart: hover or focus detail, an aria-label (or hidden table), and the "No data yet ≠ unused" rule. Implement the Sample banner, Sample/Live badges and the Calendly live merge described in Scope decisions. In the phase report, list the backend endpoints these screens would need to go live. If tokens run short, cut in this order: ActivityCalendar → Person days-active bars → donut click-to-filter. Never cut the Sample banner or badges.

## Phase 4: quality pass (light)
Lint, unit tests for each screen (including a test that every dashboard route shows the sample-data banner and the connect flow never imports from `src/sample/`, the regular-user warning, the count-mismatch acknowledgment, stop states, and Calendly showing Live data or "Connect to see live data" but never sample numbers), a forbidden-words check on admin copy (see `docs/design/README.md`), keyboard-only navigation with visible focus, and reduced motion. No Playwright screenshot suite.

## Rules
- Match the design: tokens and classes only, no ad-hoc colours, sizes or shadows. Copy text exactly as in the reference files.
- Never modify the backend. If an endpoint or field is missing, list it in the phase report and show the designed empty state.
- Every screen has designed empty, loading (skeletons, no bare spinners) and error states.

## Working efficiently
- Don't re-read a file you've already read this session. Don't explore `node_modules`, `dist` or unrelated folders.
- Make targeted edits, not full-file rewrites. Write related files in one batch.
- Run only the tests for the phase you are in; run the full frontend suite in Phase 4.
- Don't paste file contents or long logs in replies. End each phase with at most 8 lines: what was built, test results, open issues.
- After each phase, update `docs/design/PROGRESS.md` (at most 15 lines) so a fresh session can resume from it, then stop and wait for "next".
- Done when: `cd frontend && npm run lint && npm test && npm run build` pass, and the FastAPI app serves the UI at http://localhost:8000.