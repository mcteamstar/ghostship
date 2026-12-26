# Proposal

## Why

The `isolated-e2e` CI check fails intermittently with `spawn refused: ghost's shell limits don't apply on OpenAI Codex, and nobody could be asked to confirm it`. It failed on three of five runs of PR #54. The codex version is already pinned, so pinning it is not the fix.

`launch` already waits for the gateway: `_wait_gateway` in `transport/lifecycle.py` polls `/api/ready` for up to 60 seconds after the restart and returns an error if the gateway never answers. The gap is the next step. `transport/launcher.py` then polls `check_gateway_ready.py` for only 10 seconds, waiting for the built-in agent files (`kirocrew*.json`). If they are still missing, `launch` continues silently and returns `status: ready`. The e2e test dispatches to the `ghost` agent right after that, so a dispatch can run before the agent definitions exist.

This is a hypothesis. Task 1.2 must show that the refusal happens when the built-in agent files are missing before the change is treated as the fix.

## What Changes

- After the gateway is ready, `launch` waits for the built-in agent files for a bounded time. If they never appear, `launch` tears down the container and volumes and returns an error, instead of returning `ready`.
- The wait budget and failure behavior are stated in `crew-lifecycle/provisioning` as a new requirement. The current spec says only "wait for built-in agents" and does not say what happens on timeout.
- A unit test covers both outcomes: agents appear within the budget, and agents never appear.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `crew-lifecycle/provisioning`: adds a requirement that `launch` does not return `ready` until the built-in agent files are present, with a bounded wait that tears down the crew on timeout.

## Impact

- `transport/launcher.py`: the agent-readiness loop around lines 1041-1047 and the `ready` return at line 1102.
- `tests/unit/`: new launch tests for agent-file timeout and success.
- `openspec/specs/crew-lifecycle/provisioning/spec.md`: delta requirement, applied when the change is archived.
- `tests/e2e/isolated/test_service.py`: no assertion changes expected.
