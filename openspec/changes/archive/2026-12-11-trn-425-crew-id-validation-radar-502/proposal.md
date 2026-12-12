# Proposal

## Why

Two `/internal/crews/` handlers (`_handle_internal_crew_agents_get` and
`_handle_internal_crew_mail_subjects_get`) extract `crew_id` from the URL path
without applying `CREW_ID_RE` validation. Characters such as `?` and `#` survive
path splitting and would reach `_get_crew()` or be forwarded in upstream URLs,
potentially rewriting the upstream query string. `_handle_internal_crew_agents_get`
also returns `str(exc)` verbatim in 500 responses, leaking internal exception detail
to the browser. The `/internal/crews/*/bots/*/report-grant` path validates the `role`
segment but not `crew_id`. These routes are protected by `TransportSecretMiddleware`
(internal token only) so the blast radius is limited, but the inconsistency is worth
closing.

## What Changes

- Apply `CREW_ID_RE.fullmatch(crew_id)` in `_handle_internal_crew_agents_get`,
  `_handle_internal_crew_mail_subjects_get`, and `_parse_report_grant_path` before
  using the value; return 400 on mismatch
- Replace `return JSONResponse({"error": str(exc)}, status_code=500)` in
  `_handle_internal_crew_agents_get` with a generic error message; log the detail

## Capabilities

### New Capabilities
_None._

### Modified Capabilities
- `transport/crew-api-auth` — `crew_id` input validation is now consistently applied
  across all `/internal/crews/` routes

## Impact

- `transport/server.py` — validation additions in three handler functions
- `tests/unit/test_server.py` — tests for invalid `crew_id` input on internal routes
