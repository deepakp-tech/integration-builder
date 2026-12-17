# T05: Extract and verify
Day: 2
Depends on: T01, T04
Goal: One structured-output model call turns redacted shapes into a profile and config that deterministic verifiers flag as verified or unverified.
PRD refs: FR2, FR3; Accurate; Model choice and cost (MVP model); Safeguards (Model layer)

Scope: `builder/extract.py`, `builder/prompts/extract.md` (schema + 2 worked examples), `builder/verify.py`
Out of scope: `unsupported_pattern` routing (FR4, deferred: schema allows the value, job goes to FAILED),
repair (FR9, deferred), model confidence scores

Acceptance criteria:
1. Prompt holds only retrieved shapes, the profile schema and 2 worked examples; token count logged, at most 40k. [Secure]
2. Output must validate against `profile_schema.json`; invalid output fails the job with the parse error, no silent fix. [Reliable]
3. Verifiers check: path and method exist in the spec; each parameter exists for that operation; each JSONPath resolves against the response schema. Each check is stored. [Accurate]
4. Any confidence-score field is rejected. [Accurate]
5. With the fake provider replaying a recorded free-model response, steps and mappings match `configs/calendly.handwritten.json` on at least 90% of fields. [Accurate]

Tests:
- `tests/builder/test_extract.py` — 1, 2, 5 (fake provider)
- `tests/builder/test_verify.py` — good config passes; an invented path, parameter and JSONPath are each flagged unverified; 4
- `tests/builder/test_extract_live.py` (`live`) — runs the free model once on Calendly and records field accuracy; not part of Done-when

Done when: `pytest tests/builder/test_extract.py tests/builder/test_verify.py` passes
