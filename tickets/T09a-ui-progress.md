# T09a: Progress screen
Day: 4
Depends on: T08 (input: Figma frame for Progress)
Goal: Build the live Progress screen to `docs/design.md` with the pipeline, request ticker, page counter and fault board.
PRD refs: User flow step 5; FR15 (admin progress); Transparent, Usable, Reliable

Scope: `src/screens/Progress.tsx`; `src/components/{PipelineViz,RequestTicker,PageCounter,FaultBoard}.tsx`;
`src/lib/useJobEvents.ts` (SSE per `docs/api.md`); recorded event streams in `src/fixtures/`
Out of scope: Results approval, Job detail

Acceptance criteria:
1. useJobEvents consumes the SSE stream; a dropped stream shows a designed error state with a retry. [Reliable]
2. PipelineViz renders the job's stages and animates only on a stage change. [Transparent]
3. RequestTicker shows plain words by default; a blocked request has a distinct blocked state and reason. [Secure] [Usable]
4. A "Show technical details" toggle, off by default, reveals method, path and status for every request, blocked ones included. [Transparent]
5. PageCounter shows pages and records per entity. FaultBoard shows each fault case as passed or failed with a plain label. [Complete] [Reliable]
6. Approved once against the Figma frame using the fidelity checklist. Then Playwright baselines at 1280 and 1440 px: maxDiffPixelRatio 0.01, animations disabled, fonts bundled locally, dynamic regions (timestamps, hashes, counts, costs) masked. [Usable]
7. Keyboard navigable, visible focus, designed empty/loading/error states, reduced motion respected; forbidden-words check passes with the toggle off. [Usable]

Tests:
- `frontend/src/components/{PipelineViz,RequestTicker,PageCounter,FaultBoard}.test.tsx` — 2–5 on recorded streams
- `frontend/src/lib/useJobEvents.test.ts` — 1
- `frontend/tests/e2e/progress.spec.ts` (7) · `frontend/tests/visual/progress.spec.ts` (6)

Done when: `cd frontend && npm run lint && npm test && npx playwright test tests/e2e/progress.spec.ts tests/visual/progress.spec.ts` passes
