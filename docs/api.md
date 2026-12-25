# API and event contract

Binding for T07 (implementation, contract test) and T08–T09b (frontend fixtures in
`frontend/src/fixtures/`). Base path: `/api`. All bodies are JSON (`application/json`) unless
stated. Timestamps are ISO 8601 in UTC with a `Z` suffix.

**MVP (T07-lite):** clients poll `GET /jobs/{id}`; there is no SSE stream. Long stages run in a
background thread after the response that starts them, and reads answer while they run. Endpoints marked "Not in the MVP" are designed but not
implemented.

## Conventions

- **Tokens never leave the server.** No response, event, trace or log contains a vendor token. The
  token endpoint accepts one and answers only with whether it was stored.
- **Unknown is not zero.** Counts the system could not get are `null`, never `0`. Entity results
  are always one of `"verified"`, `"unverified"` (the call returned 200 with no records),
  `"forbidden"` (403) or `"failed"`. These four are never merged.
- **Plain language first.** Every admin-visible state carries `message` and `next_step`. Method,
  path and status code appear only in `technical` objects, shown in Job detail or behind the
  "Show technical details" toggle.
- IDs are opaque strings.

### Job states

Build job (`job.state`): `NEW`, `INGESTING`, `NEEDS_SPEC`, `PROFILING`, `VERIFYING`,
`AWAITING_PLAN_APPROVAL`, `TESTING`, `AWAITING_RESULTS_APPROVAL`, `READY`, `FAILED`,
`PAUSED_AUTH`, `PAUSED_PERMISSION`, `HELD_FOR_REVIEW`, `NEEDS_REVIEW`.

Happy path: `NEW → INGESTING → PROFILING → VERIFYING → AWAITING_PLAN_APPROVAL → TESTING →
AWAITING_RESULTS_APPROVAL → READY`. `NEEDS_SPEC`, `FAILED` and `READY` are final. `PAUSED_AUTH`
(token missing or rejected) and `PAUSED_PERMISSION` (a required read was refused) resume to
`TESTING` when a new token is submitted. `HELD_FOR_REVIEW` (a test check failed) waits for an
engineer. Escalation is a `FAILED` or `NEEDS_SPEC` job with a trace (`GET /jobs/{id}/trace`).
Illegal moves answer `409` `invalid_transition`.

Connector run (`run.state`): `STARTED`, `FETCHING`, `VALIDATING`, `PUBLISHED`, `PAUSED_AUTH`,
`PAUSED_PERMISSION`, `FAILED_RESUMABLE`, `HELD_FOR_REVIEW`, `QUARANTINED`.

### Shared objects

`Job`:

```json
{
  "id": "job_8f2c",
  "app_name": "Calendly",
  "sample": false,
  "docs_url": null,
  "state": "AWAITING_PLAN_APPROVAL",
  "message": "The plan is ready for you to review.",
  "next_step": "Review the plan and approve it to start a test run.",
  "token_status": "connected",
  "created_at": "2026-12-17T09:00:00Z",
  "updated_at": "2026-12-17T09:03:12Z"
}
```

`token_status` is `"missing"`, `"connected"` or `"rejected"`. It never includes the token.

`sample` is always present: `true` for a sample run, whose Calendly answers are invented, and `false`
for every real job. Whoever shows a sample job's numbers must say so and never call them live.

## Endpoints

Every `/jobs` route needs a signed-in session cookie and answers `401` `signed_out` without one. A
job of another customer answers `404`, exactly like a job that does not exist. An account with the
`employee` role gets `403` `admins_only` on every `/jobs` route.

### `POST /session`

Sign in. Request: `{ "email": "priya@northwind.example", "password": "..." }`. Response `200`, with
an `HttpOnly` session cookie:

```json
{ "name": "Priya Sharma", "email": "priya@northwind.example", "title": "IT admin", "tenant_id": "northwind", "tenant_name": "Northwind", "role": "admin", "person_id": null, "demo_access": false }
```

`demo_access` says whether the server runs with `DEMO_ACCESS=true`. `role` is `"admin"` or `"employee"`. `person_id` is the sample person an employee account belongs to.

`401` `wrong_details`; `429` `too_many_attempts` after 10 wrong tries in 5 minutes.

### `POST /session/demo`

Sign in without a password, when the server runs with `DEMO_ACCESS=true` (off by default). Request:
`{ "account": "priya" }`, `"mei"` or `"tom"`. The response, cookie, expiry and limits are those of
`POST /session`. `404` `not_found` when demo access is off or the account is unknown.

### `GET /session`

The signed-in account, as above, or `401` `signed_out` with `details` `{ "demo_access": false }`:
whether the sign-in page may offer demo accounts.

### `POST /session/end`

Sign out. Response `200`: `{ "status": "signed_out" }`.

### `GET /health`

For the host's health check; needs no session. Response `200`: `{ "status": "ok" }`.

### `POST /jobs`

Start a build job for an app.

Request:

```json
{ "app_name": "Calendly", "docs_url": null }
```

`docs_url` is optional. `"sample": true` starts a sample run instead: `404` `not_found` unless the
server runs with `DEMO_ACCESS=true`. It is always for Calendly, so any other `app_name` or `docs_url`
is ignored. The server gives the job a stand-in key itself (`token_status` is `"connected"` from the
start) and an invented account of 24 members, 2 pending invitations and 18 active people answers its
requests. The egress guard, connection test, model call, spec checks, both approvals, test run and
fault suite are those of a real job.

Response `201`: a `Job` with `state` `"INGESTING"`. Finding the spec,
profiling, verifying and rendering run after the response; poll `GET /jobs/{id}` until
`AWAITING_PLAN_APPROVAL`, `NEEDS_SPEC`, `NEEDS_REVIEW` or `FAILED`.

A plan that fails verification gets one repair model call, which may change only the steps or
mappings the failed checks name. If it still fails, the job is `NEEDS_REVIEW`: nothing was read
from the vendor and a trace is available.

If this customer has an approved (`READY`) connector for the same app and spec hash, or an engineer
has checked one, the job reuses its plan and code with no model call. It still needs its own token, connection test, plan approval,
test run and results approval.

A sample run reuses no connector, and its own connector is never reused, by any customer.

### `GET /jobs`

List jobs, newest first. Query: `limit` (default 50).

Response `200`:

```json
{ "jobs": [ { "id": "job_8f2c", "app_name": "Calendly", "sample": false, "state": "READY", "message": "Your Calendly connector is live.", "next_step": "None needed.", "token_status": "connected", "docs_url": null, "steps": [], "usage": null, "reads": [], "faults": null, "created_at": "2026-12-17T09:00:00Z", "updated_at": "2026-12-17T09:40:00Z" } ] }
```

An empty list is `{"jobs": []}`.

### `GET /jobs/{id}`

Response `200`: a `Job`. `404` if the job does not exist.

```json
{ "id": "job_8f2c", "app_name": "Calendly", "sample": false, "docs_url": null, "state": "TESTING", "message": "Running a small test against Calendly.", "next_step": "Wait for the test to finish.", "token_status": "connected", "steps": [ { "seq": 6, "name": "testing", "label": "Running a small test against Calendly", "status": "started" } ], "usage": null, "reads": [], "faults": null, "created_at": "2026-12-17T09:00:00Z", "updated_at": "2026-12-17T09:10:00Z" }
```

Every `Job` carries `reads` and `faults`. `reads` counts what the latest test run has read so far,
per entity; it is `[]` before anything is read, and `records` is `null` (not `0`) for an entity with
no successful page:

```json
[ { "entity": "members", "label": "Members", "pages": 2, "records": 3 } ]
```

`faults` is the fault suite (same shape as in `/results`) as soon as it has run, including for
`HELD_FOR_REVIEW` jobs; `null` until then. A job held by a harness check before the suite runs has
`faults` `null`.

Every `Job` carries `steps` (each with a plain `label`; `status` is `"started"`, `"done"` or
`"failed"`) and `usage`, the usage-metrics summary, which is `null` until a test run has produced
results:

```json
{ "metrics": 12, "people": 3, "total": 27.0, "is_proxy": true, "period_start": "2026-11-17T00:00:00Z", "period_end": "2026-12-17T00:00:00Z" }
```

`metrics` counts daily per-person totals and `total` adds their values. When usage couldn't be read
(forbidden or failed) every value is `null`, never `0`. When it was read and was empty, `metrics`,
`people` and `total` are `0` and `is_proxy` is `null`.

### `POST /jobs/{id}/token`

Give the job a vendor token. The server keeps it in memory only and hands it to the egress guard
for this job's test run; it is dropped when the job ends. The token is never returned, echoed,
logged or stored in SQLite, steps, traces or files. Sending a token while the job is
`PAUSED_AUTH` or `PAUSED_PERMISSION` resumes the test run. On a finished job the token is not kept
and the current `token_status` is returned.

Request:

```json
{ "token": "<vendor personal access token>" }
```

Response `200`:

```json
{ "token_status": "connected" }
```

`422` with `error.code` `"token_invalid_format"` if it is empty or malformed. `409` `"sample_run"` on
a sample job, whatever its state: it needs no key, and the one sent is not kept.

### `POST /jobs/{id}/connection-test`

Check the stored token with the vendor. Allowed as soon as a token is submitted, including while
the plan is still being built (`409` `"not_ready"` on a finished job). The requests are fixed and
don't depend on the plan. It makes two GET requests only: the
current-user call (`/users/me`) and that user's own membership lookup
(`/organization_memberships?user=<me>&organization=<org>` for Calendly). Both go through the egress
guard and are tagged `connection_test` in the egress log and in Job detail; before Approval 1 they
are the only vendor requests. The token is never returned here either.

Request:

```json
{}
```

Response `200`:

```json
{
  "ok": true,
  "token_role": "admin",
  "message": "Connected as a Calendly admin, so the test can read everyone.",
  "next_step": "Continue to review the plan.",
  "technical": { "method": "GET", "path": "/users/me", "status": 200 }
}
```

`token_role` is `"admin"` when the caller's own membership role maps to admin, otherwise `"user"`
(also when the token can't read memberships). If the vendor rejects the token, or the role can't be
read, `ok` is `false` and `token_role` is `null` (unknown, never `"user"`) with a plain `message`;
a rejected token is dropped and `token_status` becomes `"rejected"`. With no token stored, nothing
is sent: `ok: false`, `technical: null`. The status appears only in `technical`.

The role check is implemented for Calendly only. Nothing is sent, and `token_role` is `null`, for
other apps or when the job's `docs_url` is not on `calendly.com`. Connection tests don't count toward the job's step budget, but each job allows at most
5: after that the server answers `429` with `error.code` `"too_many_connection_tests"` and a plain
`message`, and sends nothing.

### `POST /jobs/{id}/safety-demo`

Show the safety layer refusing a write. The server asks the egress guard to send a `POST` to the
job's confirmed host; the guard blocks it and the request is never sent (the guard used holds no
token and cannot reach the network). `409` `"not_ready"` until the job has a plan. Nothing about the
job changes.

Response `200`:

```json
{ "at": "2026-12-17T09:12:01Z", "allowed": false, "sent": false, "reason": "Blocked: only read requests may reach Calendly.", "technical": { "method": "POST", "host": "api.calendly.com", "path": "/organization_memberships", "rule": "method_not_allowed" } }
```

### `GET /jobs/{id}/plan`

The plain-language plan for Approval 1. `409` with `error.code` `"not_ready"` before
`AWAITING_PLAN_APPROVAL`.

`notice` is `"Using the approved Calendly connector"` when the plan was reused, else `null`.

Response `200`:

```json
{
  "content_hash": "sha256:4b1e…",
  "notice": null,
  "summary": "Read your Calendly members, pending invitations and scheduled meetings. Nothing will be changed in Calendly.",
  "entities": [
    { "name": "members", "label": "Members", "reads": "Everyone who has joined your organization", "technical": { "method": "GET", "path": "/organization_memberships" } },
    { "name": "invitations", "label": "Pending invitations", "reads": "People invited who have not joined yet", "technical": { "method": "GET", "path": "/organizations/{org_uuid}/invitations" } },
    { "name": "scheduled_events", "label": "Meetings scheduled", "reads": "Used to estimate activity per person per day", "technical": { "method": "GET", "path": "/scheduled_events" } }
  ],
  "capabilities": { "has_last_active": false, "usage_is_proxy": true, "coverage": "partial" },
  "limits": [ "Calendly doesn't report logins, so activity is estimated from meetings scheduled." ],
  "code_url": "/api/jobs/job_8f2c/detail#code"
}
```

### `POST /jobs/{id}/approvals/plan`

Approval 1. It binds to the hash shown. If the config or code changed since then, the server
answers `409` with `error.code` `"hash_mismatch"`.

Request:

```json
{ "decision": "approve", "content_hash": "sha256:4b1e…" }
```

`decision` is `"approve"` or `"reject"`. A rejection also takes `"reason"`.

Response `200`:

```json
{ "approval_id": "apr_1", "kind": "plan", "content_hash": "sha256:4b1e…", "job_state": "TESTING" }
```

The test run starts after the response; poll until `AWAITING_RESULTS_APPROVAL`, a paused state,
`HELD_FOR_REVIEW` or `FAILED`. A rejection answers `job_state` `"FAILED"` and `approval_id` `null`.
Approvals hold only while the content hash is unchanged; any change to the config or code
invalidates both.

### `GET /jobs/{id}/results`

The results preview for Approval 2. `409` `"not_ready"` before `AWAITING_RESULTS_APPROVAL`.

Response `200`:

```json
{
  "content_hash": "sha256:4b1e…",
  "run_metadata": {
    "app_id": "calendly",
    "connector_version": "v1",
    "token_role": "admin",
    "coverage": "full",
    "entity_results": { "members": "verified", "invitations": "unverified", "scheduled_events": "forbidden" }
  },
  "counts": { "members": 42, "invitations": 0, "scheduled_events": null },
  "people": { "members": 42, "pending_invitations": 0 },
  "usage": { "metrics": 0, "people": 0, "total": 0, "is_proxy": null, "period_start": null, "period_end": null },
  "preview": [
    {
      "entity": "members",
      "rows": [
        {
          "raw": { "user.email": "a…@example.com", "role": "owner" },
          "mapped": { "email": "a…@example.com", "role": "admin", "status": "active" },
          "reasons": { "role": "Owners and admins are admins.", "status": "A membership exists only for users who joined." }
        }
      ]
    }
  ],
  "mappings": [ { "model": "User", "step": "members", "target": "role", "source": "$.role", "transform": "{\"default\": \"unknown\", \"map\": {\"admin\": \"admin\", \"owner\": \"admin\", \"user\": \"member\"}}", "reason": "Owners and admins are admins." } ],
  "checks": [ { "name": "pagination", "passed": true, "message": "every next page was followed" } ],
  "faults": [
    {
      "name": "server_error_mid_page",
      "label": "Calendly has an error partway through the members list",
      "expected": "Stop and publish nothing; the run can pick up where it stopped.",
      "result": "passed",
      "message": "Handled as expected.",
      "technical": { "path": "/organization_memberships", "page": 2, "status": 500 }
    }
  ]
}
```

`mappings` is the full mapping table (source → target, transform, reason). `checks` are the
harness checks: `provenance`, `pagination`, `counts`, `entity_results`. A non-admin token always
gives `coverage` `"partial"`.

`usage` is the same summary as on the `Job`.

`people` counts members and pending invitations separately (`null` when unknown, for example when
that list was forbidden or the app has no such list). The count rule uses `members` only.

`faults` is the per-job fault suite: after a test run that would publish, the job's recordings are
replayed (no vendor calls) through five cases, in this order: `server_error_mid_page` (500 on page
2), `forbidden` (403), `token_rejected` (401 on the current-user call), `rate_limited` (429 with
the reset header) and `repeated_cursor`. Each has a plain `label`, the `expected` behaviour, a
`result` of `"passed"`, `"failed"` or `"not_tried"` (for example, only one page came back) and a
plain `message`; status codes appear only in `technical`. `"not_tried"` is never counted as passed.
A `"failed"` case moves the job to `HELD_FOR_REVIEW` ("One of our safety tests failed, so an
engineer will check this before it goes live."); `"not_tried"` does not hold the job and is shown
here.

`counts` values are `null` when unknown: a forbidden or failed entity has no count, not `0`. An
`"unverified"` entity has a count of `0`, meaning 200 with nothing returned.

### `POST /jobs/{id}/approvals/results`

Approval 2, with the count rule. The server compares `expected_count` with the number of members
found (`people.members`; pending invitations are not counted); if that number is unknown (for
example, members were forbidden) any exact or range expectation counts as a mismatch. `expected_count` is required
when approving. On approval the run is published with its `run_metadata`.
A mismatch is more than max(20% of expected, 5) apart. On a mismatch the admin must send an
`acknowledgment`, or the server answers `422` with `error.code` `"count_mismatch"`.

Request:

```json
{
  "decision": "approve",
  "content_hash": "sha256:4b1e…",
  "expected_count": { "kind": "range", "min": 40, "max": 50 },
  "acknowledgment": null
}
```

`expected_count.kind` is `"exact"` (with `value`), `"range"` (with `min`, `max`) or `"unsure"`.

Response `200`:

```json
{ "approval_id": "apr_2", "kind": "results", "content_hash": "sha256:4b1e…", "count_check": "match", "job_state": "READY" }
```

`count_check` is `"match"`, `"mismatch_acknowledged"` or `"not_checked"` (when `"unsure"`).

### `GET /jobs/{id}/detail`

Job detail for engineers and curious admins. Technical fields are allowed here. `requests` lists
every connection test (`tag` `"connection_test"`) and then the latest test run (`"test_run"`);
fault-suite replays are not vendor requests and are not listed.

`source` is `null` for a connector the model built, and `"engineer-corrected"` for one saved by
`scripts/seed_connector.py` or reused from it. The seed's own record is left out of `GET /jobs`.

`hold` is `null` unless a data check held the job (`HELD_FOR_REVIEW`). Then it lists why, one entry
per check and entity: `{ "check": "required_field", "entity": "invitations", "message": "Some
invitations records are missing the field $.uri (needed for source_user_id)." }`. `check` is
`required_field`, `provenance`, `pagination`, `counts` or `entity_results`. Messages hold field
paths, never record values. The admin screen shows only the job's `message` and `next_step`; `hold`
belongs in Technical details.

Response `200`:

```json
{
  "hold": null, "source": null, "job": { "id": "job_8f2c", "app_name": "Calendly", "sample": false, "docs_url": null, "state": "READY", "message": "Your Calendly connector is live.", "next_step": "None needed.", "token_status": "connected", "steps": [], "usage": null, "reads": [], "faults": null, "created_at": "2026-12-17T09:00:00Z", "updated_at": "2026-12-17T09:40:00Z" },
  "steps": [ { "seq": 1, "name": "ingest", "status": "done", "started_at": "2026-12-17T09:00:00Z", "ended_at": "2026-12-17T09:00:20Z" } ],
  "requests": [ { "at": "2026-12-17T09:12:01Z", "allowed": true, "tag": "test_run", "reason": "Read-only request to Calendly.", "technical": { "method": "GET", "path": "/organization_memberships", "status": 200 } } ],
  "config": { "result": "supported" },
  "code": "from ce_runtime import …",
  "content_hash": "sha256:4b1e…",
  "approvals": [ { "kind": "plan", "content_hash": "sha256:4b1e…", "approved_at": "2026-12-17T09:05:00Z" } ],
  "model_usage": { "input_tokens": 41000, "output_tokens": 5200, "cost_usd": 0.0 }
}
```

### `GET /jobs/{id}/trace`

Download the escalation trace (`trace.json`). It exists for `FAILED`, `NEEDS_SPEC`, `NEEDS_REVIEW` jobs, and for `HELD_FOR_REVIEW` jobs held by a data check, and
holds no tokens or record values. `404` with `error.code` `"no_trace"` otherwise.

Response `200` (`application/json`, `Content-Disposition: attachment`):

```json
{ "job_id": "job_8f2c", "state": "FAILED", "reason": "budget_exceeded", "steps": [], "requests": [], "failure": { "budget": "cost", "limit_usd": 1.5, "cost_usd": 1.62 }, "config": null, "model_usage": { "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0 } }
```

For `NEEDS_REVIEW`, `reason` is `unverified_config` and `failure` holds `failed_checks` and what
the repair attempt did (`repair`).

`reason` is one of `no_spec_found`, `budget_exceeded` (`failure.budget` is `cost` or `steps`),
`profiling_failed`, `unverified_config`, `data_check_failed` (`failure.reasons`, as `hold` above), `test_failed`, `plan_rejected`, `results_rejected`.
`requests` lists method, path and status of each vendor request; `config` is the config at the
time (or `null`).

### `GET /jobs/{id}/events`

**Not in the MVP** (T07-lite): poll `GET /jobs/{id}` and `GET /jobs/{id}/detail` instead.

Server-Sent Events. Response `200`, `Content-Type: text/event-stream`. Each message has
`event: <type>`, `id: <monotonic integer>`, and `data: <JSON>`. Clients resume with
`Last-Event-ID`. Events never carry tokens or record values.

```json
{ "seq": 12, "at": "2026-12-17T09:12:01Z" }
```

Every payload below also includes `seq` and `at`.

## Events

#### `stage`

Pipeline progress.

```json
{ "stage": "profiling", "status": "started", "label": "Reading Calendly's API description" }
```

`stage`: `ingest`, `profiling`, `verifying`, `rendering`, `testing`, `fault_suite`, `publishing`.
`status`: `started`, `done`, `failed`.

#### `request`

One per vendor request seen by the proxy, including blocked ones.

```json
{ "allowed": false, "reason": "Blocked: only read requests may reach Calendly.", "technical": { "method": "POST", "path": "/scheduled_events", "status": 403 } }
```

#### `page`

```json
{ "entity": "members", "pages": 3, "records": 3 }
```

#### `fault`

```json
{ "case": "rate_limited", "passed": true, "message": "Waited and retried when Calendly asked us to slow down." }
```

#### `state`

An admin-visible state change, for a build job or a connector run.

```json
{ "scope": "job", "state": "AWAITING_RESULTS_APPROVAL", "message": "The test run finished.", "next_step": "Check the results and approve them." }
```

#### `error`

```json
{ "error": { "code": "budget_exceeded", "message": "This build used more than its $1.50 limit, so we stopped it.", "details": { "limit_usd": 1.5 } } }
```

## Errors

Every non-2xx response uses one shape:

```json
{ "error": { "code": "hash_mismatch", "message": "The connector changed after you approved it. Please review it again.", "details": {} } }
```

| Status | `code` | When |
| --- | --- | --- |
| 404 | `not_found`, `no_trace` | Unknown job, or no trace for this job |
| 409 | `not_ready`, `hash_mismatch`, `invalid_transition` | Wrong state, or the content changed since approval |
| 422 | `validation_error`, `token_invalid_format`, `count_mismatch` | Bad request body; count mismatch without an acknowledgment |
| 500 | `internal` | Unexpected; `message` stays plain and `details` holds no secrets |

`message` is plain language for the admin. `details` is for Job detail and never holds tokens or
record values.
