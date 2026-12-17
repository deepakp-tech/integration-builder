# AI Integration Builder (MVP)

Turns an app's OpenAPI spec into a tested, read-only connector for users and usage data. See
`CLAUDE.md` and `docs/` for details.

## Known limitations

- The token-role check is implemented for Calendly; other apps report role as unknown.
- The connection test that runs before the plan exists is Calendly-only: for other apps no request
  is sent, and the test run is the first check of the key.
- A job held by a data check before the stress tests shows only the plain held message on the admin
  screen. The failing check and entity are in Technical details and the trace.
