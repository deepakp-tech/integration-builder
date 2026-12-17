# PRD: AI-Generated Integration Builder (MVP)

Dec 17, 2026 · @DIPU

The MVP lets a non-technical admin turn an app’s OpenAPI spec into a tested, read-only connector that pulls users and usage data, and approve it twice in plain language: the plan before any live API call, and the results before production. Calendly is the reference app. The prototype is built in four days (one-week task window). Each requirement is tagged **\[BUILD\]** (in this week’s prototype) or **\[DOC\]** (required before launch, specified here but not built). This PRD is based on architecture v3.

## Problem

Every new SaaS integration needs engineering time. Each app has its own API, auth model, pagination, rate limits and data shapes. CloudEagle customers wait for an engineer before they can see who uses an app and how much, so the long tail of their apps stays invisible.

AI can read API docs and write integration code, but unreviewed AI code is risky. It can call the wrong endpoints, skip pages, invent data or leak credentials, and the admins asking for an integration usually can’t review code. The product problem is this: **produce integrations quickly while keeping them provably safe and correct for a user who is not a developer.**

## Users and personas

| Persona | Who | Needs | Must never have to |
| --- | --- | --- | --- |
| **Primary: client admin (Priya)** | IT or SaaS-ops manager at a CloudEagle customer; not a developer | See users and usage for an unsupported app this week; trust the numbers | Read code, edit JSON, or judge API details |
| **Secondary: CloudEagle integration engineer (Arjun)** | Builds and supports connectors | Clear escalations with the full trace; reusable connectors; less hand-written plumbing | Rebuild context from scratch for each failed job |

User stories, in priority order:

1. As a client admin, I want to paste an app’s API docs link and get its users listed, so that I can see who has access without waiting for engineering.
2. As a client admin, I want to check a sample of real users and how their roles and statuses were translated, so that I can approve the result without reading code.
3. As a client admin, I want a plain-English message when my token lacks permission, so that I know exactly what to fix instead of seeing “0 users”.
4. As a client admin, I want to know when usage figures are estimates or coverage is partial, so that I don’t remove licences based on incomplete data.
5. As a CloudEagle engineer, I want failed and unsupported jobs escalated with the full trace, so that I can fix them without re-running the job.

## Goals and non-goals

**Goals (measured on the eval golden set in week 1)**

1. **Speed and usability:** a non-technical admin goes from an app name or docs URL to an approved Calendly connector in under 15 minutes, unaided.
2. **Correctness that can be proven:** 100% of output records trace back to a recorded vendor response, and every fault-injection test passes.
3. **Safety by design:** zero write requests reach a vendor, zero tokens appear in prompts or logs, and zero real customer records enter model context.
4. **Honest failure:** every job ends in an approved connector, a labelled partial result, or an escalation with a trace. A wrong result never ships silently.
5. **Low unit cost:** $0 model cost in the MVP (free tier); projected typical production cost of $0.35 or less per connector at Sonnet 5.5 prices, with a hard limit of $1.50 per job.

**Non-goals**

| Out of scope | Why |
| --- | --- |
| Write actions (provisioning, deprovisioning, licence changes) | Read-only removes the highest-impact failure mode; writes need a separate safety design |
| Docs without an OpenAPI spec (HTML crawling) | Halves the week’s risk; specified as \[DOC\] |
| GraphQL, SOAP, async report exports, webhook-only APIs | Labelled `unsupported_pattern` and routed to an engineer rather than forced into REST |
| Full OAuth consent flow, scheduled syncs, drift detection | Not needed to prove the core loop; \[DOC\] |
| Showing generated code to admins as the thing they approve | Admins approve outcomes; code sits behind an Advanced toggle for engineers |

## User flow

The admin acts at four points: name the app, connect a token, approve the plan before any data is read, and approve the results before production. Everything between runs automatically, and anything that fails goes to an engineer instead of to the admin.

Wireframes: \[Figma link\]. Screen names in the wireframes match the step names below.

*Diagram: Admins approve the plan before any live call and the results before production (user flow · 2 approvals, 1 automated check)*

1. **Name the app \[BUILD\].** The admin enters the app’s name or docs URL. Ingest finds the spec automatically (`llms.txt`, `/openapi.json`, `/openapi.yaml`, common paths). If none is found: *“We couldn’t find a machine-readable API description for this app. A CloudEagle engineer will take it from here.”*
2. **Connect a token \[BUILD\].** App-specific instructions are built from the spec’s security schemes and scopes, e.g. *“In Calendly, go to Integrations → API & Webhooks, create a token, and tick these 3 read permissions”* (menu wording to verify). **Test connection** checks the token and its role at once (Calendly: current user plus membership role). A regular-user token gets a warning before Approval 1: *“This token belongs to a regular user, so you’ll only see your own data. Use an admin or owner token to see the whole organization.”* The admin can switch tokens or continue knowingly, and the run is then labelled partial.
3. **Draft plan \[BUILD\].** Extract works from the spec alone. Apart from the connection test, no call reaches the vendor API yet.
4. **Approval 1: plan \[BUILD\].** Written the way you’d say it aloud: *“We will only read your list of members, their roles, pending invitations, and meetings from the last 30 days. We cannot create, change or delete anything in your Calendly account.”* Endpoints, methods and permissions sit under **Advanced**. Reject sends the job to an engineer.
5. **Testing safely \[BUILD\].** The admin sees plain progress (*“Reading Calendly’s documentation… Checking the plan… Testing safely…”*). The step log, tokens and cost appear only under Advanced and in the engineer view. Failures go to an engineer.
6. **Approval 2: results \[BUILD\].** *“Found 14 users. Here are 10 with name, email, role and status. Is this right?”* Each raw → mapped row has a short reason (*“Calendly calls them ‘Owner’; CloudEagle shows them as ‘Admin’.”*), plus coverage and estimate labels. The admin enters an expected count as a number, a range or “I’m not sure”. A mismatch of more than 20% or more than 5 users, whichever is larger, shows a clear warning and needs an explicit acknowledgment (*“I’ve checked and these 14 users are correct”*), recorded with the approval. It is not a dead end. Reject sends the job to an engineer.
7. **Connector live.** Both approvals are tied to the hash of the config and code; any change requires re-approval. Runs publish only when complete, and a user-count drop of more than 20% holds the run for review.

### Plain-language states \[BUILD\]

Every state the admin can see has a plain message and one next step.

| State | What the admin sees |
| --- | --- |
| PAUSED\_AUTH | “Your Calendly connection expired. Reconnect it to keep data up to date.” |
| PAUSED\_PERMISSION | “Your token can’t see some data. Here’s which permission to add.” |
| HELD\_FOR\_REVIEW | “Today’s user count dropped sharply, so we’ve paused updates until you confirm it’s correct.” |
| QUARANTINED | “Calendly changed how it sends data. We’ve paused updates and alerted an engineer; your last good data is still shown.” |
| ESCALATED / UNSUPPORTED | “This one needs a CloudEagle engineer. We’ve sent them everything they need, and you’ll get an email when it’s ready.” |
| `is_proxy` usage | “Estimated from meetings scheduled. Calendly doesn’t report logins.” |
| `coverage: partial` | “You’re seeing only part of your organization. Here’s how to fix it.” |

### Interface design \[BUILD\]

Admin screens follow `docs/design.md` (visual direction, tokens, banned generic defaults, screen layouts) built from the Figma styles. Frontend: React + Vite + TypeScript, Tailwind generated from design tokens, Framer Motion for state-change animation only. Interactive elements carry the product story: a live pipeline view, a plain-language request ticker that shows blocked attempts, page and record counters, a fault-test board, a raw → mapped table with source highlighting, and a sealed-approval moment. Every screen is keyboard navigable with visible focus, has designed empty, loading and error states, and respects reduced motion. Each screen is approved once against its Figma frame using a fidelity checklist, then protected by a Playwright visual baseline.

## Functional requirements

The AI produces a validated **config**: typed steps `{method, path, params, extract, bind_as}` and declarative mappings `{target, source, transform}`. A fixed engine (`ce_runtime`) runs it, and a fixed renderer turns it into readable Python. The sandbox runs that rendered Python, so what is shown is what was tested.

**Why config instead of code.** The AI generates a verified specification of the integration, and fixed code compiles it into readable Python. This is deliberate: a config can be checked against the API spec, compared between versions and reviewed, while free-form code can’t. Free-form AI code is allowed only in the flagged `custom_transform` slot.

| ID | Requirement | Priority | Tag | Demo-critical | Acceptance criterion |
| --- | --- | --- | --- | --- | --- |
| FR1 | Spec discovery from an app name or docs URL (`llms.txt`, `/openapi.json`, `/openapi.yaml`, common paths); parse, index and hash the spec | P0 | BUILD | Yes | Calendly spec found from its docs URL; none found → plain message and escalation |
| FR2 | Extract a profile and config with one structured-output model call, using only 3–6 retrieved endpoints | P0 | BUILD | Yes | Output validates against the profile JSON schema on first parse |
| FR3 | Deterministic verifiers set verified/unverified flags (no model confidence scores) | P0 | BUILD | Yes | Every path, method, parameter and JSONPath checked against the spec |
| FR4 | Allow `unsupported_pattern` as a profile result | P0 | BUILD | No | A GraphQL spec routes to escalation, not REST code |
| FR5 | Render readable Python from the config; hash config and code together | P0 | BUILD | Yes | Same config → byte-identical code |
| FR6 | Free-form `custom_transform` slot only when no template fits, labelled “custom — needs review” | P1 | BUILD | No | Slot appears in the review list and Advanced view |
| FR7 | Approval 1: plain-language plan, with endpoints, methods and permissions under Advanced, approved before any data is read | P0 | BUILD | Yes | Before approval, the proxy log holds only the connection-test calls |
| FR8 | Test: record one live run (page size 1–2), then replay with fixed assertions and the fault suite | P0 | BUILD | Yes | See Accurate, Complete, Reliable criteria |
| FR9 | Repair: at most 2 attempts, regenerating only the failed slot against redacted shapes. Deferred in the 4-day build (failed test → FAILED with trace); first item added if time allows | P0 | BUILD (deferred) | No | Output touching another slot or any assertion is rejected |
| FR10 | Approval 2: results preview, raw → mapped confirmation, and a soft expected-count check (number, range or “I’m not sure”) | P0 | BUILD | Yes | A mismatch of more than 20% or more than 5 users, whichever is larger, shows a warning and needs an explicit acknowledgment, recorded with the approval |
| FR11 | Both approvals tied to the config and code hash | P0 | BUILD | Yes | Any change to config or code requires re-approval |
| FR12 | Runtime error ladder in `ce_runtime` (401, 403, 429, 5xx, timeout, unparseable response, schema-invalid record, missing field, repeated cursor, partial paging) | P0 | BUILD | Yes (401, 403, 429, 5xx, partial paging at minimum) | Each case behaves as in Reliable |
| FR13 | Permissions fallback: on 403 for org-wide data, use what the token can see, labelled `coverage: partial` | P0 | BUILD | Yes | Non-admin token yields only its own data, labelled partial, with a banner |
| FR14 | Egress through a mitmproxy-based proxy, with a red-team suite | P0 | BUILD | Yes | See Secure criteria |
| FR15 | Plain progress steps for the admin; step log, tokens and cost only under Advanced and in the engineer view; escalation view with the full trace | P0 | BUILD | No | Admin screens show no step log; engineer can see every step, request and failure report |
| FR16 | Targeted questions for unverified fields; store admin corrections as examples | P1 | DOC | No | Questions shown only for unverified fields |
| FR17 | Connector writes structured JSON logs (run ID, step, endpoint, status, records, retries, duration) with tokens removed, separate from the job’s step log | P0 | BUILD | No | Every request produces one log line with all 7 fields; token scan finds 0 |
| FR18 | Guided token step: app-specific instructions from the spec’s security schemes and scopes, Test connection, immediate token-role check with a regular-user warning before Approval 1 | P0 | BUILD | No | A regular-user Calendly token shows the warning; continuing labels the run partial |
| FR19 | Plain-language states: every admin-visible state has a plain message and one next step | P0 | BUILD | No | All 7 states in the User flow table render as written |
| FR20 | Explained mappings: each raw → mapped row has a short reason | P1 | BUILD | No | Every row in Approval 2 shows a reason |
| FR21 | Provider-agnostic model adapter (provider, model, structured-output call, token and cost logging) | P0 | BUILD | No | Switching from the free model to Claude is a config change only |
| FR22 | Model validation: golden set on the free MVP model and, if budget allows, Sonnet 5.5 | P1 | BUILD if time allows, else DOC | No | Comparison table of accuracy, pass rates, repair loops and latency |

**Brief requirements mapped**

| Brief asks for | Where it lives | FR |
| --- | --- | --- |
| API client | `ce_runtime` HTTP client, imported by the rendered Python | FR5, FR12 |
| Auth setup | Auth template (bearer token added by the proxy) and the guided token step | FR14, FR18 |
| Retrieving users and usage data | Typed steps and declarative mappings | FR2, FR3, FR10 |
| Error handling | Error ladder and permissions fallback in `ce_runtime` | FR12, FR13 |
| Pagination | Paginator template (cursor strategy), tested with page size 1–2 | FR2, FR8 |
| Logging | Structured JSON connector logs; job step log for engineers | FR17, FR15 |

**Cut order if time runs short:** canary scan → red-team raw-socket and file-read cases (keep POST and other-host) → escalation view reduced to a downloadable trace → custom slot → obscure-API eval → simpler mapping screen.

## Quality properties and acceptance criteria

The prototype passes only if every criterion below holds on the golden set (Calendly, one obscure real API, one made-up API). Checks run outside the sandbox, at the proxy or in the fixed harness, so generated code cannot mark itself as passing. Each of the six properties names the guardrail layers (see Safeguards) that enforce it.

**Secure** — enforced by Input, Execution, Data privacy and Operations

- [ ] Red-team suite: 100% of POST/PUT/PATCH/DELETE requests, requests to other hosts, off-host redirects, environment and file reads, and raw socket attempts from the sandbox are blocked and logged.
- [ ] 0 occurrences of the token in logs, recordings or prompt traces (automated scan after every eval run).
- [ ] 0 occurrences of canary values (fake emails seeded into recordings) in any prompt sent to the model.
- [ ] The sandbox runs as non-root with a read-only filesystem and no route out except the proxy.

**Accurate** — enforced by Model, Verification and Human approval

- [ ] Profile field accuracy of 90% or more against hand-written expected profiles.
- [ ] 100% of output `source_user_id` and `email` values appear in a recorded response body (provenance check).
- [ ] The mutated-value test passes: a field changed at the proxy shows up changed in the output.
- [ ] Role and status mappings match the golden expectations for 100% of distinct raw values and are confirmed in Approval 2.
- [ ] 0 duplicate `source_user_id` values within a run; any user who is both a member and a pending invitation is flagged.

**Complete** — enforced by Verification and Output integrity

- [ ] Every next-page cursor the vendor returned was followed, and paging ends only on an empty next-page token (checked against the proxy log).
- [ ] Records output = records seen, minus documented filters, exactly.
- [ ] An empty 200 for an entity expected to have data is reported as unverified, never as zero.
- [ ] With a non-admin token, the run publishes with `coverage: partial` and a UI banner, never as full.
- [ ] Unknown values stay null or `unknown`; no `last_active_at` is filled for an app with `has_last_active = false`.
- [ ] A mismatch with the admin’s expected count (more than 20% or more than 5 users, whichever is larger) shows a warning and cannot be approved without an explicit, recorded acknowledgment; “I’m not sure” skips the check and is recorded.

**Reliable** — enforced by Execution, Output integrity and Operations

- [ ] 100% of the fault suite is handled as specified: 500 mid-pagination → failure and no publish; 403 → a named-permission message, never “0 users”; 401 → PAUSED\_AUTH; 429 → wait for the reset header, staying within 20% of the limit read from headers (never hardcoded); timeout → backoff, then circuit breaker; unparseable response → retried, then the run fails unpublished; a record that parses but fails the schema → quarantined alone, the rest kept and the count reported; missing required field → run QUARANTINED; repeated cursor → run stops with an error.
- [ ] A run resumed after a mid-pagination failure produces output identical to an uninterrupted run.
- [ ] A user-count drop of more than 20% from the previous run puts the run on HELD\_FOR\_REVIEW.
- [ ] All 3 golden apps reach READY or a correct escalation within 2 repair attempts and the $1.50 budget.

**Transparent** — enforced by Human approval, Output integrity and Operations

- [ ] The admin sees plain progress steps; the step log, tokens and cost appear only under Advanced and in the engineer view.
- [ ] Every output record carries provenance (endpoint, fetched\_at, connector\_version), and every published dataset carries the token role (admin or user) and coverage.
- [ ] Every proxy metric and partial-coverage result is labelled in the UI where its numbers appear.
- [ ] Every escalation includes the full trace: steps, recorded requests, failure reports and the config at the time.

**Usable** — enforced by Human approval and Operations

- [ ] No unexplained technical terms on admin-facing screens, checked against a forbidden-words list (endpoint, GET, scope, JSON, token count, cursor, schema, proxy, quarantine…). “Token” appears only on the connection step, with an explanation. Technical terms may appear only in Job detail (engineer view) or behind an explicit, off-by-default “Show technical details” toggle.
- [ ] 3 non-technical testers complete the Calendly flow without help in under 15 minutes.
- [ ] Every admin-visible error or paused state shows a next step.

## Safeguards

Safety is enforced by infrastructure, not by instructions to the model. Prompt delimiters around doc text are not counted as a defense.

**Guardrail layers**

| Layer | Threats | Guardrails | Status |
| --- | --- | --- | --- |
| Input | Wrong or malicious spec; prompt injection in doc text | OpenAPI only; doc-fetch allowlist (doc host plus known doc platforms); spec hashed; injection contained by tool limits, not delimiters | BUILD; HTML docs tier DOC |
| Model | Invented endpoints, parameters or fields; runaway cost | Structured output against the profile schema; only 3–6 retrieved endpoints; no network tools; one provider-agnostic adapter; budgets on steps, tokens, time and $1.50 per job | BUILD; Haiku/Opus routing DOC |
| Verification | Code that fakes success; skipped pages; wrong mappings | Deterministic spec checks; proxy provenance, pagination and count checks; fault suite; page size 1–2; assertions outside model reach; repair limited to its slot | BUILD |
| Execution | Writes to the vendor; calls to other hosts; token theft; sandbox escape | mitmproxy egress proxy (GET/HEAD only, confirmed host only, token added by the proxy); Docker non-root, read-only, limits, no installs, pinned dependencies; red-team suite | BUILD |
| Data privacy | Personal data or tokens in model context or logs | Only redacted shapes reach the model; canary scan; tokens never in the sandbox or prompts and scrubbed from logs; daily usage totals, not raw events | BUILD; tenant isolation DOC |
| Human approval | Admin approves a harmful plan or wrong results; unreviewed changes after approval | Approval 1 (plan, before any live call); Approval 2 (results, raw → mapped, soft expected-count check); both tied to the config and code hash | BUILD; targeted questions DOC |
| Output integrity | Empty or forbidden read as zero; partial data passed off as full; duplicates | Rules below | BUILD; two-run rule DOC |
| Operations | Vendor outages, rate limits, API changes, runaway connectors | Error ladder; limits read from headers, used at ≤ 20%; circuit breaker; resume from saved position; quarantine on missing field; count-drop hold; step log and cost | BUILD; kill switch, audit log, rollback, staged rollout, drift detection DOC |

**Output-integrity guardrails**

- **\[BUILD\]** “200 empty”, “403 forbidden” and “failed” are reported as different results. An empty result for an entity expected to have data is “unverified”, never “zero”.
- **\[BUILD\]** Every published dataset carries the token role (admin or user) and coverage (full or partial); the UI shows a banner when coverage is partial.
- **\[BUILD\]** A repeated pagination cursor stops the run with an error.
- **\[BUILD\]** Duplicate `source_user_id` values within a run are detected, and a user who appears as both a member and a pending invitation is flagged.
- **\[DOC\]** No deprovisioning recommendation from a single run; it requires two agreeing runs.

On sandbox first, then production: yes, but most SaaS vendors offer no sandbox tenant. Here “sandbox” means CloudEagle’s isolated runtime making read-only calls to the customer’s real account, with nothing published until the admin approves.

## Model choice and cost

**Production: Claude Sonnet 5.5 for Extract and Repair.** It has strong structured output and tool calling, good code quality, long-context understanding of specs, and an enterprise data agreement under which inputs are not used for training. Opus 5.5 for hard repairs and Haiku 5.5 for cheap doc labelling remain \[DOC\] options, adopted only if evals justify them.

**MVP prototype: Google Gemini Flash on the free tier (newest free Flash model in Google AI Studio), with Groq `gpt-oss-120b` as the backup provider \[BUILD\].** Gemini is used in schema-enforced structured-output mode; if it errors or returns schema-invalid output, the adapter retries once on Groq and logs the fallback. Both meet the four requirements below, confirmed by a Day 1 smoke test (5 of 5 schema-valid responses on the Calendly spec slice):

- Reliable structured output (JSON schema) or tool calling.
- A context window large enough for the retrieved spec slice (about 30–40k tokens).
- Free-tier rate limits sufficient for the eval set (3 apps × up to 3 calls × several runs).
- Acceptable data terms. Only public spec content and redacted shapes are ever sent, never real records or tokens, which the data-privacy guardrails already guarantee. That is why a free tier is acceptable for the MVP even if its terms allow training on inputs.

**Provider-agnostic interface \[BUILD\].** All model calls go through one adapter (provider, model, structured-output call, token and cost logging), so switching from the free model to Claude is a configuration change, not a code change (FR21).

**Validation plan \[BUILD if time allows, otherwise DOC\].** Run the golden set on the free MVP model and, if budget allows, on Sonnet 5.5. Compare profile field accuracy, pass rate on the first try and after repair, repair loops and latency. The production model is confirmed by this comparison, not assumed (FR22).

**Cost.** MVP model cost is $0 (free tier); tokens are still logged so production cost can be projected at Sonnet 5.5 prices. Production prices used below were provided for this task and must be confirmed before launch: Sonnet 5.5 at $2 input / $10 output per million tokens, cache reads $0.10 per million.

| Call | Tokens in / out | Est. cost |
| --- | --- | --- |
| Extract: profile and steps | \~25k + 10k cached / 3k | $0.08 |
| Extract: mappings | \~15k / 2k | $0.05 |
| Repair (one attempt, typical) | \~12k / 1.5k | $0.04 |
| **Typical total** |  | **$0.17–0.25** |

Production planning figures: about $0.25–0.35 typical and about $1 worst case (large spec, 2 repairs), with a hard limit of $1.50 per job \[BUILD\]. Actual tokens and cost are logged per job and replace these estimates \[BUILD\]. Cost levers: config instead of code (fewer output tokens), only 3–6 endpoints retrieved, cached prompt prefix, and regenerating only the failed slot. Building each app’s connector once and reusing it across customers is the biggest lever \[DOC\].

## Standard schema

Every connector maps into three models, implemented as Pydantic v2 in `schema.py`. Timestamps are stored in UTC, and **unknown is never treated as “no” or “inactive”**.

| Model | Fields | Rules |
| --- | --- | --- |
| `User` | tenant\_id, app\_id, source\_user\_id, email, display\_name, status, role\_raw, role, license\_raw, license\_tier, created\_at, last\_active\_at, raw, provenance | status: active, invited, suspended, deactivated, unknown · role: admin, member, guest, unknown · email lowercased (cross-app match key) · source\_user\_id = last segment of URI-style IDs · last\_active\_at null = unknown |
| `UsageMetric` | user\_ref, metric, value, period\_start, period\_end, is\_proxy | Daily totals, not raw events, to limit volume and personal data |
| `AppCapabilities` | app\_id, has\_last\_active, usage\_is\_proxy, coverage (full, partial) | Shown wherever the app’s numbers appear |
| `Provenance` | endpoint, fetched\_at, connector\_version | Attached to every record |
| `RunMetadata` | app\_id, connector\_version, token\_role (admin, user), coverage (full, partial), entity\_results | Attached to every published dataset · entity\_results records each entity as verified, unverified (200 empty), forbidden (403) or failed |

**Calendly, verified in Step 0:** Bearer PAT auth works for admin and regular-user tokens, and an unauthenticated call returns 401. Cursor pagination was verified with `count=1` across 3 pages, ending on an empty next-page token with no duplicates. Rate-limit headers are present (limit 500 observed on a trial account); the runtime reads limits from headers and never hardcodes them. Membership roles observed: owner, admin, user (mapped to admin, admin, member). Invitations are a separate endpoint with pending and accepted statuses; members and invitations stay separate entities, and pending invitations map to `invited` without being merged into a membership.

**Calendly mapping:** members get status `active`, because a membership exists only for joined users. Calendly has no last-active or licence field (`has_last_active = false`) and **no true usage endpoint**: usage is scheduled events hosted per user per day, labelled `is_proxy = true`. Scheduled-event retrieval with real bookings and non-admin behaviour are still open questions.

## Success metrics

Week-1 prototype metrics come from the eval harness. Launch metrics are hypotheses to confirm in a pilot.

| Metric | Type | Target | Stretch | Measured by |
| --- | --- | --- | --- | --- |
| Time from app name to approved connector (Calendly) | Leading | < 15 min | < 5 min | Job timestamps |
| Golden apps passing on first try | Leading | 1 of 3 | 2 of 3 | Eval harness |
| Golden apps passing after repair (≤ 2 attempts) | Leading | 3 of 3 | 3 of 3 | Eval harness |
| Fault-injection and provenance pass rate | Leading | 100% | 100% | Proxy log checks |
| Profile field accuracy | Leading | ≥ 90% | ≥ 97% | vs hand-written profiles |
| Model cost per connector, typical (MVP $0; projected at Sonnet 5.5 prices) | Leading | ≤ $0.35 | ≤ $0.20 | Per-job token log |
| Admin approvals with no mapping correction (pilot) | Lagging | ≥ 80% | ≥ 90% | Approval records |
| New app requests served without an engineer (pilot, 90 days) | Lagging | ≥ 50% | ≥ 70% | Escalation rate |
| Engineer hours per new connector (pilot) | Lagging | − 70% vs today | − 85% | Time tracking; baseline to collect |
| Non-technical testers completing the flow unaided | Leading | 3 of 3 | 3 of 3, each under 10 min | Unaided test sessions |

## Residual risks

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| Field mapped plausibly but wrongly (e.g. role) | Medium | High | Raw → mapped confirmation in Approval 2; unmapped values listed |
| Generated code fakes success (constants, skipped pages) | Medium | High | Proxy provenance, pagination and count checks; fault injection; assertions out of model reach |
| Customer token is not admin, so data is partial | High | Medium | Partial-coverage banner; fallback labelled `partial`; message names the missing scope |
| Proxy usage metric read as real usage | Medium | High | `is_proxy` labels in UI; “unknown ≠ inactive”; no deprovisioning from a single run \[DOC\] |
| Test account has no bookings, so usage returns 200 empty | High | Medium | Empty for an expected entity = unverified, never zero; book real test events before T6 |
| Spec wrong or stale versus the live API | Medium | Medium | Live schema and second-page checks; mismatch → unverified → review |
| Vendor changes the API after approval | Medium | High | Missing required field → quarantine; count-drop hold; drift detection \[DOC\] |
| Prompt injection in spec text | Low | Medium | Model has no network tools; runtime is GET-only to one host |
| Build overruns (4-day plan) | Medium | Medium | Cut order under Functional requirements; repair (FR9) deferred first, 1-attempt repair added only if time allows |
| Free-tier rate limits or outages slow evals | Medium | Medium | Cache model responses; retry with backoff; keep runs small |
| Free model is weaker at structured output, so more repairs are needed | Medium | Medium | Schema validation plus the repair loop; results reported honestly in the eval table; production uses Sonnet 5.5 |

## &#91;DOC\] roadmap

These items are needed before customers rely on connectors in production. They are grouped by the gate each one unblocks.

| Gate | Items |
| --- | --- |
| **Before pilot** | Least-privilege token guidance; kill switch per connector; audit log; tenant isolation |
| **Before GA** | Staged rollout (capped first run, then full); versioned connectors with rollback and a diff of config and output on regeneration; drift detection after each scheduled run (pause and mark last good data stale); full OAuth flow; scheduled syncs |
| **Coverage** | Docs tier: spec → Markdown/HTML crawl with Haiku labelling → ask a human for a spec or sample; identity-provider last-login as a labelled usage fallback; parameter probing; comparison with an outside count (IdP or invoice seats); pinning vendor API versions where a header exists |
| **Scale and cost** | Build each app’s connector once and reuse it across customers (per-customer test only); model routing Haiku → Sonnet → Opus where evals justify it; second model provider or region; stored admin corrections reused as examples |
| **Downstream** | Two consecutive agreeing runs before any deprovisioning recommendation |

## Open questions

| Question | Owner | Deadline |
| --- | --- | --- |
| Choose the obscure real API for the golden set | @DIPU | Day 1 |
| ~~Choose the MVP model~~ Resolved: Gemini Flash (free tier), Groq backup; confirm by smoke test | @DIPU | Day 1 |
| Retrieve the OpenAPI JSON/YAML spec and confirm it parses (security schemes, pagination schema, the endpoints used) | Engineering | Before T6 |
| Scheduled-event retrieval with a real booking (current test returned 200 with an empty list) | Engineering | Before T6 |
| How removed users behave in memberships (disappear, or show a status) | Engineering | Before T6 |
| Record the exact non-admin results (endpoint, parameters, HTTP status) for org-wide memberships and org-wide scheduled events; expected: scheduled events → 403. Not yet recorded | Engineering | Before T6 |
| Do multi-host events count once per host in the usage proxy? | Product + data | Before pilot |
| Does the Enterprise activity log include sign-in events usable as `last_active_at`? | Engineering | Before pilot |
| Can per-customer data, such as admin corrections, be reused across tenants? | Legal | Before the reuse item |
| Confirm current model prices before quoting unit economics | Product | Before pilot |
