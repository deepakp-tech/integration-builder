# T07: Orchestrator, approvals, API and events
Day: 3
Depends on: T04, T05, T06
Goal: A job state machine runs ingest → extract → Approval 1 → test → Approval 2 with budgets, hash-bound approvals, the count rule, server-side token handling and an escalation trace, behind the API in `docs/api.md`.
PRD refs: FR7 (gate), FR10 (count rule), FR11, FR13; Safeguards (Human approval, Model, Output integrity layers); Transparent, Secure

Scope: `app/{states,orchestrator,approvals,tokens,trace,events,api}.py` (`events.py`: SSE at `/jobs/{id}/events`)
Out of scope: repair loop (FR9: a test failure → FAILED with trace), UI, scheduled runs

Acceptance criteria:
1. Build-job and connector-run states match the PRD state machines; illegal transitions raise. [Reliable]
2. Before Approval 1 the proxy log holds only the connection-test calls. [Secure]
3. Approvals store the config + code hash; any change invalidates both. [Secure]
4. Count rule: mismatch when |actual − expected| > max(20% of expected, 5); ranges and "I'm not sure" handled; acknowledgment text stored. [Complete]
5. Budgets on steps, tokens, wall time and $1.50 → FAILED with the reason; FAILED and NEEDS_SPEC jobs write `trace.json`. [Reliable] [Transparent]
6. Published runs carry `RunMetadata`; a partial run is never published as full. [Transparent]
7. Events: stage changes; each request (allowed or blocked, plain reason, plus method/path/status for the technical toggle); page and record counts; fault results. No tokens or record values. [Transparent]
8. The token submitted through the API is held server-side only (in memory, or an encrypted local file for the MVP). It is never returned to the frontend and never written to SQLite, events, traces or logs. The orchestrator passes it to the proxy for that job only. [Secure]
9. Implemented routes and response models match `docs/api.md`. [Reliable]

Tests:
- `tests/app/test_states.py` (1) · `test_approvals.py` (2, 3) · `test_count_rule.py` (4; expected 10 → mismatch above 15, 100 → above 120)
- `tests/app/test_budget.py` (5) · `test_api.py` (happy path, fake provider, replay mode; 6) · `test_events.py` (7)
- `tests/app/test_token_handling.py` — 8: scans the database, every event and `trace.json` for the token
- `tests/app/test_contract.py` — 9: implemented routes and response models compared with `docs/api.md`

Done when: `pytest tests/app` passes
