# PRD: AI-Generated Integration Builder (MVP)

Dec 17, 2026 · @DIPU

The MVP lets a non-technical admin turn an app’s OpenAPI spec into a tested, read-only connector that pulls users and usage data, and approve it twice in plain language: the plan before any live API call, and the results before production. Calendly is the reference app. The prototype is built in one week. Each requirement is tagged **\[BUILD\]** (in this week’s prototype) or **\[DOC\]** (required before launch, specified here but not built). This PRD is based on architecture v3.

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

1. **Speed:** an admin goes from pasting a spec URL to an approved Calendly connector in under 15 minutes of elapsed time, with no engineer involved.
2. **Correctness that can be proven:** 100% of output records trace back to a recorded vendor response, and every fault-injection test passes.
3. **Safety by design:** zero write requests reach a vendor, zero tokens appear in prompts or logs, and zero real customer records enter model context.
4. **Honest failure:** every job ends in an approved connector, a labelled partial result, or an escalation with a trace. A wrong result never ships silently.
5. **Low unit cost:** typical model cost of $0.35 or less per connector, with a hard limit of $1.50 per job.

**Non-goals**

| Out of scope | Why |
| --- | --- |
| Write actions (provisioning, deprovisioning, licence changes) | Read-only removes the highest-impact failure mode; writes need a separate safety design |
| Docs without an OpenAPI spec (HTML crawling) | Halves the week’s risk; specified as \[DOC\] |
| GraphQL, SOAP, async report exports, webhook-only APIs | Labelled `unsupported_pattern` and routed to an engineer rather than forced into REST |
| Full OAuth consent flow, scheduled syncs, drift detection | Not needed to prove the core loop; \[DOC\] |
| Showing generated code to admins as the thing they approve | Admins approve outcomes; code sits behind an Advanced toggle for engineers |

## User flow

The admin acts at three points: paste the spec, approve the plan before any live API call, and approve the results before production. Everything between runs automatically, and anything that fails goes to an engineer instead of to the admin.

*Diagram: Admins approve the plan before any live call and the results before production (user flow · 2 approvals, 1 automated check)*

1. **Paste spec URL \[BUILD\].** The admin pastes the OpenAPI link and connects a read-only API token.
2. **Draft plan \[BUILD\].** Ingest and Extract work from the spec alone. No call reaches the vendor API yet.
3. **Approval 1: plan \[BUILD\].** A plain-language plan lists the endpoints to be called, confirms every call is GET, names the read scopes the token needs (Calendly: `users:read`, `organizations:read`, `scheduled_events:read`) and the data to be read (members, roles, pending invitations, scheduled events as a usage proxy). Nothing touches the API until the admin approves. Reject sends the job to an engineer.
4. **Live test \[BUILD\].** A live step log shows Generate → Test → Repair (at most 2), with tokens and cost. Failures and `unsupported_pattern` results go to engineer review with the full trace.
5. **Approval 2: results \[BUILD\].** *“Found 14 users. Here are 10 with name, email, role and status. Is this right?”* Below that is a raw → mapped table for status and role (`owner → admin`, `pending → invited`), the token role and coverage (with a banner when coverage is partial), and labels for proxy metrics. The admin enters the approximate user count they expect; a large mismatch blocks approval. The technical profile and code sit behind **Advanced**. Reject sends the job to an engineer.
6. **Connector live.** Both approvals are tied to the hash of the config and code; any change requires re-approval. Runs publish only when complete, and a user-count drop of more than 20% holds the run for review.

## Functional requirements

The AI produces a validated **config**: typed steps `{method, path, params, extract, bind_as}` and declarative mappings `{target, source, transform}`. A fixed engine (`ce_runtime`) runs it, and a fixed renderer turns it into readable Python. The sandbox runs that rendered Python, so what is shown is what was tested.

| ID | Requirement | Priority | Tag | Acceptance criterion |
| --- | --- | --- | --- | --- |
| FR1 | Ingest an OpenAPI 3.x spec from a URL, parse it with code, build an endpoint index, hash it | P0 | BUILD | Calendly spec parsed; no spec → `NEEDS_SPEC → ESCALATED` |
| FR2 | Extract a profile and config with one structured-output model call, using only 3–6 retrieved endpoints | P0 | BUILD | Output validates against the profile JSON schema on first parse |
| FR3 | Deterministic verifiers set verified/unverified flags (no model confidence scores) | P0 | BUILD | Every path, method, parameter and JSONPath checked against the spec |
| FR4 | Allow `unsupported_pattern` as a profile result | P0 | BUILD | A GraphQL spec routes to escalation, not REST code |
| FR5 | Render readable Python from the config; hash config and code together | P0 | BUILD | Same config → byte-identical code |
| FR6 | Free-form `custom_transform` slot only when no template fits, labelled “custom — needs review” | P1 | BUILD | Slot appears in the review list and Advanced view |
| FR7 | Approval 1: plain-language plan (endpoints, all-GET methods, read scopes, data to be read) approved before any live API call | P0 | BUILD | The proxy log holds no vendor request before approval |
| FR8 | Test: record one live run (page size 1–2), then replay with fixed assertions and the fault suite | P0 | BUILD | See Accurate, Complete, Reliable criteria |
| FR9 | Repair: at most 2 attempts, regenerating only the failed slot against redacted shapes | P0 | BUILD | Output touching another slot or any assertion is rejected |
| FR10 | Approval 2: results preview, raw → mapped confirmation and expected-count check before production | P0 | BUILD | A large mismatch between the admin’s expected count and the result blocks approval |
| FR11 | Both approvals tied to the config and code hash | P0 | BUILD | Any change to config or code requires re-approval |
| FR12 | Runtime error ladder in `ce_runtime` (401, 403, 429, 5xx, timeout, malformed JSON, missing field, repeated cursor, partial paging) | P0 | BUILD | Each case behaves as in Reliable |
| FR13 | Permissions fallback: on 403 for org-wide data, use what the token can see, labelled `coverage: partial` | P0 | BUILD | Non-admin token yields only its own data, labelled partial, with a banner |
| FR14 | Egress through a mitmproxy-based proxy, with a red-team suite | P0 | BUILD | See Secure criteria |
| FR15 | Escalation view for FAILED, UNSUPPORTED and QUARANTINED jobs with the full trace; step log, tokens and cost per job | P0 | BUILD | Engineer can see every step, request and failure report |
| FR16 | Targeted questions for unverified fields; store admin corrections as examples | P1 | DOC | Questions shown only for unverified fields |

## Quality properties and acceptance criteria

The prototype passes only if every criterion below holds on the golden set (Calendly, one obscure real API, one made-up API). Checks run outside the sandbox, at the proxy or in the fixed harness, so generated code cannot mark itself as passing. Each property names the guardrail layers (see Safeguards) that enforce it.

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

**Reliable** — enforced by Execution, Output integrity and Operations

- [ ] 100% of the fault suite is handled as specified: 500 mid-pagination → failure and no publish; 403 → a named-permission message, never “0 users”; 401 → PAUSED\_AUTH; 429 → wait for the reset header, staying within 20% of the limit read from headers (never hardcoded); timeout → backoff, then circuit breaker; malformed JSON → retried, then the run fails unpublished; missing required field → run QUARANTINED; repeated cursor → run stops with an error.
- [ ] A run resumed after a mid-pagination failure produces output identical to an uninterrupted run.
- [ ] A user-count drop of more than 20% from the previous run puts the run on HELD\_FOR\_REVIEW.
- [ ] All 3 golden apps reach READY or a correct escalation within 2 repair attempts and the $1.50 budget.

**Transparent** — enforced by Human approval, Output integrity and Operations

- [ ] Every job shows a step log, tokens used and cost in the UI.
- [ ] Every output record carries provenance (endpoint, fetched\_at, connector\_version), and every published dataset carries the token role (admin or user) and coverage.
- [ ] Every proxy metric and partial-coverage result is labelled in the UI where its numbers appear.
- [ ] Every escalation includes the full trace: steps, recorded requests, failure reports and the config at the time.

## Safeguards

Safety is enforced by infrastructure, not by instructions to the model. Prompt delimiters around doc text are not counted as a defense.

**Guardrail layers**

| Layer | Threats | Guardrails | Status |
| --- | --- | --- | --- |
| Input | Wrong or malicious spec; prompt injection in doc text | OpenAPI only; doc-fetch allowlist (doc host plus known doc platforms); spec hashed; injection contained by tool limits, not delimiters | BUILD; HTML docs tier DOC |
| Model | Invented endpoints, parameters or fields; runaway cost | Structured output against the profile schema; only 3–6 retrieved endpoints; no network tools; budgets on steps, tokens, time and $1.50 per job | BUILD; Haiku/Opus routing DOC |
| Verification | Code that fakes success; skipped pages; wrong mappings | Deterministic spec checks; proxy provenance, pagination and count checks; fault suite; page size 1–2; assertions outside model reach; repair limited to its slot | BUILD |
| Execution | Writes to the vendor; calls to other hosts; token theft; sandbox escape | mitmproxy egress proxy (GET/HEAD only, confirmed host only, token added by the proxy); Docker non-root, read-only, limits, no installs, pinned dependencies; red-team suite | BUILD |
| Data privacy | Personal data or tokens in model context or logs | Only redacted shapes reach the model; canary scan; tokens never in the sandbox or prompts and scrubbed from logs; daily usage totals, not raw events | BUILD; tenant isolation DOC |
| Human approval | Admin approves a harmful plan or wrong results; unreviewed changes after approval | Approval 1 (plan, before any live call); Approval 2 (results, raw → mapped, expected-count check); both tied to the config and code hash | BUILD; targeted questions DOC |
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

**Claude Sonnet 5.5 runs both AI steps (Extract and Repair).** It is strong at structured output, tool calls and code, and the spec slice fits easily in one prompt. All calls go through one model interface, so changes are decided by eval results. Haiku 5.5 for cheap doc labelling and Opus 5.5 for hard repairs are \[DOC\] options, adopted only if evals show a gain.

Prices used (as provided for this task; confirm against current list prices before launch): Sonnet 5.5 at $2 input / $10 output per million tokens, cache reads $0.10 per million.

| Call | Tokens in / out | Est. cost |
| --- | --- | --- |
| Extract: profile and steps | \~25k + 10k cached / 3k | $0.08 |
| Extract: mappings | \~15k / 2k | $0.05 |
| Repair (one attempt, typical) | \~12k / 1.5k | $0.04 |
| **Typical total** |  | **$0.17–0.25** |

Planning figures: about $0.25–0.35 typical and about $1 worst case (large spec, 2 repairs), with a hard limit of $1.50 per job \[BUILD\]. Actual tokens and cost are logged per job and replace these estimates \[BUILD\]. Cost levers: config instead of code (fewer output tokens), only 3–6 endpoints retrieved, cached prompt prefix, and regenerating only the failed slot. Building each app’s connector once and reusing it across customers is the biggest lever \[DOC\].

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
| Time from spec URL to approved connector (Calendly) | Leading | < 15 min | < 5 min | Job timestamps |
| Golden apps passing on first try | Leading | 1 of 3 | 2 of 3 | Eval harness |
| Golden apps passing after repair (≤ 2 attempts) | Leading | 3 of 3 | 3 of 3 | Eval harness |
| Fault-injection and provenance pass rate | Leading | 100% | 100% | Proxy log checks |
| Profile field accuracy | Leading | ≥ 90% | ≥ 97% | vs hand-written profiles |
| Model cost per connector, typical | Leading | ≤ $0.35 | ≤ $0.20 | Per-job token log |
| Admin approvals with no mapping correction (pilot) | Lagging | ≥ 80% | ≥ 90% | Approval records |
| New app requests served without an engineer (pilot, 90 days) | Lagging | ≥ 50% | ≥ 70% | Escalation rate |
| Engineer hours per new connector (pilot) | Lagging | − 70% vs today | − 85% | Time tracking; baseline to collect |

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
| Week overruns | Medium | Medium | Cut order: custom slot → obscure-API eval → simpler mapping screen |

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
| Retrieve the OpenAPI JSON/YAML spec and confirm it parses (security schemes, pagination schema, the endpoints used) | Engineering | Before T6 |
| Scheduled-event retrieval with a real booking (current test returned 200 with an empty list) | Engineering | Before T6 |
| How removed users behave in memberships (disappear, or show a status) | Engineering | Before T6 |
| Exact non-admin results for org-wide memberships and org-wide scheduled events (expected: scheduled events → 403) | Engineering | Before T6 |
| Do multi-host events count once per host in the usage proxy? | Product + data | Before pilot |
| Does the Enterprise activity log include sign-in events usable as `last_active_at`? | Engineering | Before pilot |
| Can per-customer data, such as admin corrections, be reused across tenants? | Legal | Before the reuse item |
| Confirm current model prices before quoting unit economics | Product | Before pilot |
