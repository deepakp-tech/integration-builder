# Second-App Generality Check: Clerk

- **App chosen & why:** **Clerk** (`https://clerk.com`) — a widely used SaaS authentication and organization-management platform with a public OpenAPI 3.x specification and `GET /users` + `GET /organization_memberships` + `GET /invitations` endpoints, tested with **no live vendor calls** and **no app-specific code changes**.

## 1. Spec Discovery (`builder.discover.discover`)
- **Input:** `https://clerk.com`
- **Spec URL found:** `https://clerk.com/openapi.json`
- **Candidates tried:** `https://clerk.com/llms.txt`, `https://clerk.com/.well-known/agent-skills/index.json`, `https://clerk.com/openapi.json`
- **Base URL in spec:** `https://api.clerk.com/v1` (89 `GET` operations)

## 2. Retrieval (`builder.retrieve.retrieve` + `builder.shapes.build_shapes`)
- **Endpoints chosen (3 of 4 intents matched):**
  1. `GET /organization_memberships` (`members` intent) — query params: `order_by`, `limit`, `offset`; response keys: `data`, `total_count`
  2. `GET /invitations` (`invitations` intent) — query params: `status`, `query`, `email_address`, `order_by`, `paginated`, `limit`, `offset`; response: array of invitation objects
  3. `GET /logs/groups/{group_id}/events` (`usage` intent) — required path param `group_id`; query params: `started_at`, `limit`, `starting_after`; response keys: `data`, `cursor`
- **Endpoints skipped:** `current_user` intent found no `/users/me` or `/me`; `GET /users` was skipped because `INTENTS["members"]` matched `/organization_memberships$` first.

## 3. Auth & Pagination Detected
- **Auth:** `bearerAuth` (`type: http`, `scheme: bearer`, `bearerFormat: sk_<environment>_<secret value>`) — matches `auth.type = "bearer"` in `builder/profile_schema.json`.
- **Pagination:**
  - `limit` / `offset` with `{data, total_count}` on `/organization_memberships` (and optional `paginated` toggle / bare JSON array on `/invitations`).
  - Cursor ID (`starting_after` query param + `cursor` response field) on `/logs/groups/{group_id}/events`.
  - **No `next_page` URL** is returned anywhere.

## 4. Extraction & Verification (`builder.extract.extract` → `builder.verify.verify`)
- **Model run:** `gemini/gemini-3.5-flash-lite` (`input_tokens=5053`, `output_tokens=27`, `latency_ms=2189`, `fallback_used=false`).
- **Extracted profile:**
  ```json
  {
    "result": "unsupported_pattern",
    "reason": "The API responses do not provide a next-page URL for pagination across operations."
  }
  ```
- **Verification checks:**
  - `builder.profile.validate_profile(profile)`: **passed** (valid `unsupported_pattern` schema).
  - `builder.verify.verify(profile, index)`: `verified=False`, **`0 / 0` checks run** (`checks: []`), because `verify()` returns immediately when `profile["result"] != "supported"`.
  - `builder.render.render(profile)`: **not runnable** (`KeyError: 'base_url'`, as expected for `unsupported_pattern`).

## 5. Template Compatibility Assessment
**Needs a new template / runtime pattern (cannot run with existing templates):**
1. **Unsupported pagination (`limit`/`offset` and `starting_after` cursor token):** `builder/profile_schema.json` (`pagination.strategy`) and `ce_runtime/paginate.py` only support `cursor_next_url` (a full next-page URL in the response body).
2. **Unbound path parameter without `current_user`:** Clerk has no `/users/me` step, so `GET /logs/groups/{group_id}/events` has an unsatisfiable required `{group_id}` path parameter.
3. **Top-level array response & retrieval pattern:** `GET /invitations` returns a top-level array unless `paginated=true` is passed, and `builder/retrieve.py` picked `/logs/groups/{group_id}/events` (audit/log events) + `/organization_memberships` instead of `GET /users`.
