# Design

## Context

The isolated lane's `run.sh` already builds a full disposable stack (transport +
portal + radar), runs `test_service.py` against it, then runs `npm run e2e`. Adding
a `pytest tests/e2e` invocation at the end of `run.sh` reuses the same running stack.
`GHOSTSHIP_E2E_URL` and `GHOSTSHIP_E2E_API_KEY` are already exported at that point.

## Exclusions

`-k "not steer and not reauth"` excludes:
- `TestSteerTool` — requires real AI to follow a mid-turn redirect
- `TestBackendReauthCycle` — interactive human device-approval flow

`TestKiroAuthCycle` is already gated by `GHOSTSHIP_E2E_KIRO_AUTH` and skips
automatically. `TestCaptainStatusStoppedCrew` skips if `GHOSTSHIP_E2E_PODMAN_SOCKET`
is unreachable — the isolated lane has a reachable `PODMAN_SOCK` but it's passed as
inline env to `test_service.py` only. Set `GHOSTSHIP_E2E_PODMAN_INSTANCE` to
`$MACHINE_NAME` (already exported at that point in `run.sh`) so the captain stopped-crew
test also runs.

## Decision

Single `pytest` invocation appended to `run.sh` after `npm run e2e`. Set
`GHOSTSHIP_E2E_PODMAN_INSTANCE="$MACHINE_NAME"` as inline env. Extend CI job timeout
from 90 → 120 minutes.
