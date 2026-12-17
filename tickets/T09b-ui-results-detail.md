# T09b: Results approval and Job detail
Day: 4
Depends on: T09a (input: Figma frames for Results approval and Job detail)
Goal: Build Results approval and Job detail to `docs/design.md`, with hash-bound approval and plain state messages.
PRD refs: User flow steps 6–7; Plain-language states; FR10, FR11, FR13, FR15 (Job detail), FR19 (promoted); Accurate, Usable, Transparent

Scope: `src/screens/{ResultsApproval,JobDetail}.tsx`; `src/components/{MappingTable,CountBar,CoverageBanner,StateMessage}.tsx`; reuses SealedApproval;
built on `src/fixtures/` matching `docs/api.md` first, then connected to the real API
Out of scope: per-row mapping reasons (FR20), editing config from the UI

Acceptance criteria:
1. Preview shows the user count and 10 samples (name, email, role, status). [Accurate]
2. MappingTable lists every distinct raw status and role; selecting a row highlights its source field in the sample record. [Accurate]
3. CountBar compares the expected count (number, range or "I'm not sure") with the actual one; past the threshold it needs typed acknowledgment and is never a dead end. [Usable]
4. Approve sends the hash with SealedApproval; a stale hash shows the re-approval message and returns to the approval step. [Secure]
5. CoverageBanner and the estimate label appear wherever their numbers appear; all 7 states show their message and one next step. [Transparent] [Usable]
6. Job detail shows the profile, rendered code, step log, tokens and cost, method/path/status per request, and a trace download. [Transparent]
7. Each screen approved once against its Figma frame using the fidelity checklist. Then Playwright baselines at 1280 and 1440 px: maxDiffPixelRatio 0.01, animations disabled, fonts bundled locally, dynamic regions (timestamps, hashes, counts, costs) masked. [Usable]
8. Keyboard navigable, visible focus, designed empty/loading/error states, reduced motion respected. [Usable]

Tests:
- `frontend/src/components/{MappingTable,CountBar,CoverageBanner,StateMessage}.test.tsx` — 2, 3, 5
- `frontend/src/screens/{ResultsApproval,JobDetail}.test.tsx` — 1, 4, 6 on fixtures
- `frontend/tests/e2e/results.spec.ts` (full flow to approval; 8) · `frontend/tests/visual/results.spec.ts` (7)

Done when: `cd frontend && npm run lint && npm test && npx playwright test tests/e2e/results.spec.ts tests/visual/results.spec.ts` passes
