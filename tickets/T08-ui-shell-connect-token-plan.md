# T08: UI shell, Connect, Token, Plan approval
Day: 3
Depends on: T01 (`docs/api.md` → fixtures); T07 for the e2e test only (input: Figma frames)
Goal: Build the React shell and the Connect, Token and Plan-approval screens to `docs/design.md`, including SealedApproval.
PRD refs: User flow steps 1–4; FR1, FR7, FR11, FR18 (minimal, promoted); Usable, Secure

Scope: `frontend/` (Vite + React + TS; Tailwind theme from `tokens.css`, default palette removed; Framer Motion; lucide-react),
`src/app/Shell.tsx`, `src/screens/{Connect,Token,PlanApproval}.tsx`, `src/components/SealedApproval.tsx`, `src/lib/api.ts`,
`src/fixtures/` (match `docs/api.md`), `src/copy/`, Vitest + Playwright config; FastAPI serves the build
Out of scope: Progress, Results approval, Job detail; component kits; spec-generated token instructions (FR18 full)
Only if the T01 safety valve fired: start by doing T01 criteria 7–8 (`docs/design.md`, `tokens.css`) and add `tests/test_design_files.py` to Done-when.

Acceptance criteria:
1. Lint fails on colours, sizes or shadows outside `tokens.css`, arbitrary Tailwind values and default palette classes. [Usable]
2. Screens run on `src/fixtures/` first, then on the real API with only the base URL changed. [Reliable]
3. Connect accepts an app name or docs URL. Token runs Test connection and the role check; a regular-user token shows the PRD warning, and continuing marks coverage partial. [Transparent]
4. Plan approval shows the plain plan; endpoints, methods and permissions sit under Advanced. [Usable]
5. Approve sends the hash and plays SealedApproval (150–300 ms, ease-out); reduced motion switches state with no animation. [Secure] [Usable]
6. Each screen is approved once against its Figma frame using the fidelity checklist. Then Playwright baselines at 1280 and 1440 px: maxDiffPixelRatio 0.01, animations disabled, fonts bundled locally, dynamic regions (timestamps, hashes, counts, costs) masked. [Usable]
7. Keyboard-only flow works with a visible token-based focus ring; empty, loading and error states are designed, each with a next step. [Usable]
8. Forbidden-words check passes over `src/copy/` and rendered screens ("token" allowed on Token only; Job detail and "Show technical details" content exempt). [Usable]

Tests:
- `frontend/src/**/*.test.tsx` (Vitest + RTL, on fixtures) — 2–5, including reduced motion
- `frontend/tests/e2e/flow-part1.spec.ts` — 7, against the API in replay mode (needs T07)
- `frontend/tests/visual/part1.spec.ts` (6) · `frontend/tests/copy.test.ts` (8)

Done when: `cd frontend && npm run lint && npm test && npx playwright test tests/e2e/flow-part1.spec.ts tests/visual/part1.spec.ts` passes
