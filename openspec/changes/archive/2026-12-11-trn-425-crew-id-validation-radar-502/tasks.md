# Tasks

## 1. Validate crew_id on internal routes

- [x] 1.1 In `transport/server.py`, import `CREW_ID_RE` from `transport.files` (or
  `files` in the container flat import) in the internal handler section. Add a
  `CREW_ID_RE.fullmatch(crew_id)` check in `_handle_internal_crew_agents_get` and
  `_handle_internal_crew_mail_subjects_get` immediately after extracting `crew_id`
  from the path; return 400 on mismatch.
  Verify: `grep -n "CREW_ID_RE" transport/server.py` shows the new validation sites.

- [x] 1.2 In `_parse_report_grant_path`, add `CREW_ID_RE.fullmatch(crew_id)` to the
  existing validation check alongside the `role` validation.
  Verify: a request with `crew_id="bad?id"` to any of the three routes returns 400.

- [x] 1.3 (Review extension) The delta spec requires *all* `/internal/crews/{crew_id}/`
  handlers to validate; add the same `CREW_ID_RE.fullmatch` 400 check to
  `_handle_internal_crew_bots_get`, `_handle_internal_crew_mail_history_get`, and
  `_handle_internal_crew_auth_refresh_post`.
  Verify: invalid `crew_id` on those three routes returns 400 without registry access.

## 2. Fix 502 body leak

- [x] 2.1 In `_handle_internal_crew_agents_get`, replace
  `return JSONResponse({"error": str(exc)}, status_code=500)` with
  `return JSONResponse({"error": "internal error"}, status_code=500)`.
  The exception detail is already logged on the line above.
  Verify: `grep -n 'str(exc)' transport/server.py` returns nothing in the internal
  handler functions.

- [x] 2.2 (Review extension) The delta spec's no-leak requirement covers internal
  crew routes generally; replace the remaining `str(exc)` 500 bodies in
  `_handle_internal_crews_get` and `_handle_internal_crew_mail_subjects_get` with
  generic `"internal error"` (detail stays in the server log).
  Verify: `grep -n 'str(exc)' transport/server.py` returns nothing.

## 3. Tests

- [x] 3.1 Add unit tests for the new validation: mock a request with
  `crew_id="bad?crew"` for each of the three affected handlers and assert HTTP 400.
  Add a test for the 500 body: mock `_get_crew` to raise, assert the response body
  does not contain exception text.
  Verify: `bash scripts/run.sh --unit` passes.

- [x] 3.2 (Review extension) Add tests for the 1.3/2.2 extensions: 400 on invalid
  `crew_id` for bots, mail-history, and internal auth-refresh routes, and no
  exception-text leak in the 500 bodies of `_handle_internal_crews_get` and
  `_handle_internal_crew_mail_subjects_get`.
  Verify: `bash scripts/run.sh --unit` passes.

## Workflow follow-up

- Archive this change after verification.
