# 4-day build plan (v3)

Complete pack: `CLAUDE.md`, `PLAN.md`, `docs/architecture.md` and 11 tickets: T01, T02, T03, T04,
T05, T06, T07, T08, T09a, T09b, T10. No ticket has been removed; T06 (Render + harness) is required
by T07. The old `tickets/T09-ui-progress-results-detail.md` is replaced by T09a and T09b; delete it.

## Schedule
| Day | Tickets | Evening |
| --- | --- | --- |
| 1 | T01 Scaffold + contracts, T02 ce_runtime, T04 Ingest (closes the spec open question early) | Figma frames, part 1 |
| 2 | T03 Egress + sandbox, T05 Extract + verify, T06 Render + harness | Figma frames, part 2 |
| 3 | T07 Orchestrator + API, T08 UI shell → Plan approval (built against API fixtures) | — |
| 4 | T09a Progress, T09b Results + Job detail, T10 Evals + demo | Demo video |

## Dependency diagram
```
T01 ──┬──> T02 ─────────────────────────────┐
      ├──> T04 ──> T05 ─────────────────────┼──> T06 ──> T07 ─ ─ ─(e2e only)─ ─ ┐
      ├──> T03 ─────────────────────────────┘                                    │
      └──> T08 (fixtures from docs/api.md) ─────────────────────────────────────┴──> T09a ──> T09b ──> T10
```
- T04 depends only on T01; T05 on T04; T06 on T02, T03, T05; T07 on T04–T06.
- T08 depends on T01 for development (fixtures) and on T07 only for its e2e test.
- Critical path: T01 → T04 → T05 → T06 → T07 → T08 e2e → T09a → T09b → T10.

## Changes from the original split
- UI is React + Vite + TS, Tailwind built from `tokens.css`, Framer Motion and lucide-react. FastAPI
  serves the build, so setup stays at 2 commands.
- `docs/api.md` (T01) is the contract: T07 is tested against it, and the UI builds on fixtures that
  match it, so UI work is not blocked by the backend.
- T09 is split into T09a (Progress) and T09b (Results approval + Job detail). This gives 11 tickets,
  one over the original limit of 10.
- The request ticker shows plain words by default. Method, path and status codes appear only in Job
  detail or behind the "Show technical details" toggle, which the forbidden-words test exempts.
  **PRD follow-up:** the Usable criteria need the same one-line exception.
- Four non-demo-critical items are kept at minimum size because a demo-critical item or the brief
  needs them: FR17 (logging), FR21 (adapter), FR18 (token entry + role check), FR19 (state messages).
- Made-up API uses an unusual cursor field and an API-key header, so `ce_runtime` keeps one paginator.
- Proxy runs in reverse-proxy mode; the runtime rewrites same-host absolute `next_page` URLs to the
  proxy base URL and stops on any other host.

## If buffer time appears
1. 1-attempt repair (regenerate only the failed slot, same verifiers). This is FR9 at minimum size.

## Deferred (PRD ID)
| Item | PRD ID |
| --- | --- |
| `unsupported_pattern` routing | FR4 |
| `custom_transform` free-form slot | FR6 |
| Repair loop (≤ 2 attempts, slot-only regeneration) | FR9 |
| Targeted questions for unverified fields; stored corrections | FR16 |
| App-specific token instructions generated from the spec | FR18 (full) |
| Per-row reasons on raw → mapped values | FR20 |
| Free model vs Sonnet 5.5 validation run | FR22 |
| Obscure real API in the golden set | Success metrics, Open questions |
| Red-team raw-socket and file-read cases (if cut) | FR14 (Secure criteria) |
| 3 non-technical tester sessions (run after the build) | Usable criteria |
| All [DOC] roadmap items | [DOC] roadmap |

## Risks to the 4-day plan
| Risk | Day | Effect | Mitigation |
| --- | --- | --- | --- |
| T01 now carries schema, adapter, store, `api.md` and design files | 1 | Day 1 overruns | Safety valve (only if needed): design files move to the start of T08; `api.md` stays |
| "Before T6" open questions unanswered (no real booking) | 1–2 | T06 cannot verify usage | Book 2 test meetings and record non-admin results on Day 1 |
| mitmproxy + Docker networking takes longer than planned | 2 | T03 or T06 slips | Reverse-proxy mode; addon unit tests run without Docker; Docker tests marked separately |
| Free model gives invalid structured output, with no repair loop | 2 | T05 fails on Calendly | T01 smoke test and T05 live test; use JSON-schema mode or tool calling; if it still fails, build the 1-attempt repair first |
| Figma frames not ready | 3–4 | Fidelity approval and baselines blocked | Frames are drawn on the Day 1–2 evenings; T08 builds on fixtures meanwhile |
| Day 4 holds three sessions (T09a, T09b, T10) plus the demo video | 4 | Day 4 overruns | Start the `--live` evals unattended while building T09b; apply the Day 4 cut order |
| Visual baselines are noisy | 3–4 | Spurious failures | Fixed viewports, local fonts, animations off, dynamic regions masked; only the owner updates baselines |
| Free-tier rate limits; Calendly trial expiry | 1–4 | Slow or blocked live calls | Fake provider replays everywhere; record fixtures on Days 1–2 |

## Cut order if a day slips
PRD cut order applies first: canary scan → red-team raw-socket/file-read cases → escalation view as a
downloadable trace → custom slot (deferred) → obscure-API eval (deferred) → simpler mapping screen.
- Day 1 (safety valve, used only if T01 runs long): T01 criteria 7–8 (`docs/design.md`, `tokens.css`,
  `tests/test_design_files.py`) move to the start of T08; `docs/api.md` stays in T01. By default they
  stay in T01. Next cut: move T02's resume test into T06.
- Day 2: T03 Docker red-team tests move into the T10 eval run (addon unit tests stay); T06 fault suite
  keeps the demo-critical minimum (401, 403, 429, 5xx, partial paging), the rest moves to T10.
- Day 3: T08 e2e test moves to Day 4 (fixture-based tests stay); budgets enforce only steps and cost.
- Day 4, in order: FaultBoard becomes a static list in Job detail → RequestTicker without animation →
  MappingTable source highlighting → Job detail shows only the trace download → drop the made-up API
  → live evals on Calendly only. Keyboard, focus, designed states and token checks are never cut.
