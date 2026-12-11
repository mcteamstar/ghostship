# Design

## Context

`CREW_ID_RE` is defined in `transport/files.py` and already imported in
`transport/server.py` (lines 275, 293). Three internal handler functions extract
`crew_id` from the URL path without validating it. The fix adds `CREW_ID_RE.fullmatch`
checks in-line — no new imports, no new abstractions.

The 502 body leak: `str(exc)` on a `KeyError` from `_get_crew` would expose the
crew_id; on a registry error it could expose file paths. Replace with
`"crew agent list unavailable"` / `"internal error"` as appropriate. The exception
is already logged at the line above.

## Decision

Add `CREW_ID_RE.fullmatch(crew_id)` immediately after the path split in each of the
three functions, returning 400. Replace `str(exc)` with a generic string in the
one 500 response that exposes it. No refactor needed — changes are localized.
