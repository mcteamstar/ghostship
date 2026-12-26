# Proposal

## Why

The `isolated-e2e` CI check fails intermittently with `spawn refused: ghost's shell limits don't apply on OpenAI Codex, and nobody could be asked to confirm it`. It failed on three of five runs of PR #54 and passed on the others. The codex version is already pinned, so pinning it is not the fix.

The launcher does not enforce the spec. `crew-lifecycle/provisioning` requires that a gateway that does not respond within 30 seconds makes `launch` tear down the container and return an error. `transport/launcher.py` waits only 10 seconds, then continues and returns `status: ready`. The e2e test dispatches right after that, so a spawn can run before the gateway is ready.

## What Changes

- Make the post-restart gateway wait in `launch` follow the spec: wait up to 30 seconds, and if the gateway still does not answer, tear down the container and volumes and return an error. The launcher must not return `ready` for a crew whose gateway did not respond.
- Add a test for the not-ready path, so a slow gateway fails the launch instead of passing silently.
- The e2e test keeps its current assertions. Its failure should change from an intermittent spawn refusal to a clear launch error if the gateway is not ready.

No requirement changes. The spec already states this behavior, so this change is a code fix. It sets `skip_specs: true`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. `crew-lifecycle/provisioning` already states the required behavior.

## Impact

- `transport/launcher.py`: the readiness loop around lines 1041-1049 and the `ready` return at line 1102.
- `tests/unit/`: a new not-ready launch test.
- `tests/e2e/isolated/test_service.py`: no assertion changes expected.
- Open: the refusal's source is in the crew base image, not this repo. The fix is justified by the spec mismatch alone, but it is not yet proven to remove the refusal. See `design.md`.
