# Proposal

## Why

Ghostship provisions Academy personas as named KiroCrew members. The release branch now verifies each member's standing thread before routing dispatch and Captain. It records binding keys in the crew registry. A reconciliation that loses a race with gateway recovery can still return a stale key to its caller. Close that gap and verify durable identity and history before expanding use of the Bot APIs.

## What Changes

- Keep the implemented enrollment path that reconciles deployed roles with their existing named Bots and stores verified standing threads. Ensure superseded results cannot reach dispatch.
- Route member dispatch and Captain through verified bindings while preserving headless dispatch and the existing retained-task lifecycle.
- Pilot one reviewer on pinned KiroCrew 0.14.2 and 0.15.0-rc.5. Evaluate private memory and native report reads as opt-in experiments after continuity passes.

## Capabilities

### New Capabilities

### Modified Capabilities

- `crew-lifecycle/member-enrollment` records verified Bot bindings and defines reconciliation and pilot memory behavior.
- `task-orchestration/dispatch` uses verified bindings for single and batch dispatch.

## Impact

Crew provisioning, wake and restart, the crew registry, dispatch, Captain, and compatibility testing. Academy continues to supply role templates. Ghostship continues to own retained tasks and schedules.
