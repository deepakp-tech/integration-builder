# T10: Evals and demo prep
Day: 4
Depends on: T09b
Goal: Prove the six properties on Calendly and a made-up API, and make setup and demo repeatable.
PRD refs: Success metrics; Quality properties; Residual risks

Scope: `evals/madeup_api/{spec.yaml,server.py}`, `evals/run_evals.py`, `evals/results.md`, `README.md`, `DEMO.md`
Out of scope: obscure real API (deferred), free model vs Sonnet comparison (FR22), usability sessions (after the build), repair (FR9)

Acceptance criteria:
1. Made-up API uses an unusual cursor (`meta.continuation`) and an `X-Api-Key` header; the builder reaches Approval 2 or a correct escalation. [Accurate]
2. `run_evals.py` writes a metrics table: profile field accuracy, first-try pass, fault-suite and provenance pass rates, tokens, cost, time. [Transparent]
3. With `--live`, the free model runs at least once per golden app; `results.md` reports live accuracy separately from replayed results. [Accurate] [Transparent]
4. Red-team tests, the fault suite, the token scan and the full Playwright suite run inside the evals and pass. [Secure] [Reliable] [Usable]
5. README gives 2-command setup: `docker compose up` (builds the frontend), then open http://localhost:8000. [Usable]
6. README states that repair is designed (PRD FR9) but deferred, and that one retry is the first item added with spare time. [Transparent]
7. `DEMO.md` scripts the demo by property, with exact steps for an admin token and a regular-user token. [Complete]

Tests:
- `tests/evals/test_madeup_server.py` — server pages correctly and rejects requests without the key
- `tests/evals/test_runner_smoke.py` — `--offline` run completes with the fake provider

Done when: `python evals/run_evals.py --offline` exits 0 and writes `evals/results.md` (the `--live` run is recorded separately)
