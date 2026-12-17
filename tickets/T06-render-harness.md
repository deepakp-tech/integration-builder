# T06: Render and test harness
Day: 2
Depends on: T02, T03, T05
Goal: Render config into readable Python, hash both, and prove correctness through the proxy with record/replay assertions and the fault suite.
PRD refs: FR5, FR8, FR12; Accurate, Complete, Reliable criteria
Before starting: close the four "Before T6" open questions (spec parse, real booking, removed users, non-admin results) and save redacted recordings.

Scope: `builder/render.py` + template (imports `ce_runtime`), `harness/{record,replay,assertions,suite}.py`
Out of scope: repair (FR9), UI, scheduled runs

Acceptance criteria:
1. Same config gives byte-identical code; hash = SHA-256 of config + code. [Transparent]
2. Live record run goes sandbox → proxy with `count=1`, so every entity pages and Calendly's absolute `next_page` URLs are rewritten to the proxy (T02 criterion 3); the token comes from the test env per T03 criterion 3. [Complete] [Secure]
3. Replay assertions run outside the sandbox: every output ID and email appears in a recorded body; every `next_page` was followed; records out = records seen minus filters. [Accurate]
4. Each entity's result is reported as verified, unverified (200 empty), forbidden (403) or failed. [Complete]
5. Fault suite through the proxy: 500 mid-page fails without publishing; 403 names the permission, never "0 users"; 401 → PAUSED_AUTH; 429 waits for reset; timeout → breaker; unparseable response vs schema-invalid record handled separately; missing field → QUARANTINED; repeated cursor → error; resume identical; mutated value propagates. [Reliable]
6. The sandbox cannot write to `harness/` or the recordings. [Secure]

Tests:
- `tests/harness/test_render.py` — 1
- `tests/harness/test_assertions.py` — 3, 4 on replayed recordings; 2 checked from the proxy log (every request went to the proxy host)
- `tests/harness/test_fault_suite.py` (`docker`) — 5, 6

Done when: `pytest tests/harness && pytest -m docker tests/harness/test_fault_suite.py` passes
