# Design handoff: SaaS Manager frontend

Source of truth for the UI. Build React from these files; do not copy their template syntax.

The palette is **Cobalt**. `tokens.css` holds the current values; `harbor` keeps its name but is now
cobalt, the brand and action colour. The older `screens/*.dc.html` files show the previous colours:
use them for layout, copy and states, not for colour.

## Files
- `tokens.css`: every colour, type, spacing, radius, depth and motion token, plus the component
  classes (`.btn-*`, `.badge .b-*`, `.banner .bn-*`, `.input`, `.table`, `.tabs`, `.conn/.node/.wire`,
  `.skel`, `.seal`, `.enter`). Port it as `frontend/src/styles/tokens.css` unchanged; build the
  Tailwind theme from its variables and remove Tailwind's default palette.
- `screens/*.dc.html`: one reference file per screen or shared component. They use a canvas
  template format: `{{x}}` = data hole, `<sc-for>` = map, `<sc-if>` = conditional,
  `<dc-import name="X">` = child component, `class Component extends DCLogic` + `renderVals()` =
  the screen's state and sample data. Read them for layout, copy, states and behaviour only.
  Inline `style` values are the intended layout values; for colour, use the matching token or class.

## Screen map
| Reference file | Route | Notes |
| --- | --- | --- |
| `Main.dc.html` | `/` Overview | Attention list, summary strip, weekly-active line chart (hover), status donut (hover, click filters table), app table with tabs, search, empty search state, usage meters |
| `Person.dc.html` | `/people/:id` | Person search, profile, summary, days-active bars (hover detail), 30-day activity calendar, apps table, unused and new-joiner banners |
| `Connect.dc.html` | `/connect` | Key steps, Test connection (busy, owner, regular user, rejected), empty-key error, locked Continue |
| `Plan.dc.html` | `/jobs/:id/plan` | Plain plan, technical details toggle, approve (seal), send to engineer (with Undo) |
| `Progress.dc.html` | `/jobs/:id/progress` | Live activity with "Show technical details", read-so-far counters, stress-test board, feed-dropped and done banners |
| `Results.dc.html` | `/jobs/:id/results` | Summary, 10-person preview, raw → mapped with source highlight, expected-count bars, acknowledgment, approve (seal) |
| `Sidebar.dc.html` | shared `Sidebar` | Nav with active item and attention count |
| `FlowHeader.dc.html` | shared `FlowHeader` | Connection line for stages connect, plan, test, review, live |
| `DesignSystem.dc.html` | none | Component states to match (hover, focus, pressed, disabled, busy, invalid) |
| `States.dc.html` | `/dev/states` (dev only) | Every empty, loading, error and paused state with its exact copy |

## Rules carried from the design
- Public Sans for UI; IBM Plex Mono only for technical details. Tabular numbers for figures.
- Status colours are meanings, not decoration: moss = healthy/verified, ochre = attention/estimate,
  brick = blocked/failed, harbor = actions and live work, grey = not connected.
- "No data yet" (app not connected) is never shown as zero or "unused".
- Admin copy stays plain; method, path and status codes only in Job detail or behind
  "Show technical details".
- Motion 150–300 ms ease-out, on state change only; all motion off under reduced motion.
- Charts are hand-built SVG components (no chart library), each with hover detail and an
  accessible label or hidden table.

## Forbidden words
endpoint, GET, POST, scope, JSON, cursor, schema, proxy, quarantine, token, payload

These never appear in admin-facing copy (`frontend/src/copy/`), in any form (plurals included).
They are allowed in Job detail and behind "Show technical details". GET and POST mean the request
methods, so the ordinary words "get" and "post" are fine. Checked by
`frontend/src/test/copy.test.ts`.
