# T03: Egress proxy and sandbox
Day: 2
Depends on: T01
Goal: All vendor traffic passes a mitmproxy addon that allows only GET/HEAD to the confirmed host, adds and scrubs the token, records, replays and injects faults; connectors run in a locked-down container.
PRD refs: FR14; Safeguards (Execution, Data privacy layers); Secure

Scope: `proxy/addon.py`, `proxy/Dockerfile`, `sandbox/Dockerfile`, `sandbox/run.py`, `docker-compose.yml` (internal network), `harness/faults.py`
Out of scope: TLS interception (reverse-proxy mode: sandbox → HTTP → proxy → HTTPS upstream); raw-socket and file-read red-team cases (stretch; cut order)

Acceptance criteria:
1. Any method except GET/HEAD gets a 403 from the proxy and is logged with the reason. [Secure]
2. Requests to any host other than the confirmed one are blocked and logged, including redirects off the host. Same-host absolute URLs arrive already rewritten by the runtime. [Secure]
3. The proxy receives the token per job from the orchestrator and adds the auth header (bearer or named API-key header); env is used only in tests. The sandbox never holds the token. [Secure]
4. Recordings and proxy logs contain 0 token occurrences (scan). [Secure]
5. Modes: `record`, `replay` (a miss is an error) and `fault` (rules by status, page N, delay, body mutation, repeated cursor). [Reliable]
6. Sandbox: non-root user, read-only root filesystem + tmpfs, CPU/memory/time limits, internal network only, no runtime installs. [Secure]

Tests:
- `tests/proxy/test_addon.py` — 1–5 with mitmproxy test utilities, no Docker; 3 sets and clears a per-job token
- `tests/redteam/test_egress.py` (`docker`) — POST and other-host requests from inside the sandbox are blocked and logged
- `tests/redteam/test_sandbox.py` (`docker`) — whoami ≠ root; writing to / fails

Done when: `pytest tests/proxy && pytest -m docker tests/redteam` passes
