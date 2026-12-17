# Frontend progress (prompt.md; plan approved)

- Done: backend fixes (incl. "api: held reason", "api: safety demo"), static UI, Phases 1-3.
- Phase 3: Overview, Person, drawers, savings, renewals, filters, ⌘K, toasts, tour, safety demo.
- Node is at ~/.local/node: `export PATH=~/.local/node/bin:$PATH`.
- Phase 4 and final: forbidden-words test, scripts/seed_connector.py, README. No Playwright suite.
- Connect flow must never import from src/sample/ (tested). Calendly is never sample data (tested).
- No live model/vendor calls made; screens checked against a fake-model server.
- Gaps: preview has 3 rows per entity (prompt: 10); plan text mislabels invitations (overridden);
  States.dc.html promises an email the backend never sends.
- Dashboards need, to go live: app portfolio, usage history, licences, renewals and prices,
  people directory, per-person usage, unused-seat lists. Admin/owner not distinguished.
- Leave the user's uncommitted builder/, model/ and test changes alone.
