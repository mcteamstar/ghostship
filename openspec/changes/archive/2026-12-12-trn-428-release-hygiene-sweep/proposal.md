# Proposal

## Why

The indy review of release/0.15.1 flagged a batch of low-effort hygiene items with
no design weight: stale error messages that steer operators at a retired env var,
GitHub Actions pinned by mutable major tag rather than SHA, a KeyError race in the
dashboard-delete path, pyflakes-visible dead code in `lifecycle.py`, five unused
exports in `radar/web`, and an internal deployment name leaking through archived
planning records. Addressing them in a single sweep keeps the backlog clean without
warranting individual changes.

## What Changes

- **`bin/lib/agent_backends.py`** (M5) — Remove/rewrite the four error messages
  that tell operators to set `GA_AGENT_BACKENDS` (retired in TRN-213, now
  `GA_CREW_AGENT`); following the printed remediation currently has no effect
- **`.github/workflows/test.yml`** (L3) — Pin `actions/checkout`, `actions/setup-python`,
  `actions/setup-node`, `actions/upload-artifact` by SHA instead of mutable major tag
- **`transport/dashboard_routes.py`** (L4) — Guard the dashboard-delete/pop path
  against `KeyError` when a concurrent nuke removes the crew between the list lookup
  and the pop; return 404 rather than 500
- **`transport/lifecycle.py`** (L5) — Remove the latent `NameError` forward
  annotation (`socket.socket` referenced without `socket` imported in that scope),
  remove ineffective `global` declarations, clean up unused `e` bindings in except
  clauses
- **`radar/web/src/`** (M17) — Delete the 5 dead exported functions that are
  exported but never imported anywhere in the app
- **`openspec/changes/archive/`** (L10) — Replace 21 occurrences of the internal
  deployment name `starport` with `<deploy-host>` in archived OpenSpec change
  records, consistent with the existing `<deploy-host>` placeholder convention

## Capabilities

### New Capabilities
_None — hygiene only. `skip_specs: true`._

### Modified Capabilities
_None._

## Impact

- `bin/lib/agent_backends.py` — error message text only
- `.github/workflows/test.yml` — SHA-pinned action refs
- `transport/dashboard_routes.py` — one guard addition
- `transport/lifecycle.py` — annotation and dead-code cleanup
- `radar/web/src/` — export deletions (no behavior change)
- `openspec/changes/archive/` — text substitution in historical records
