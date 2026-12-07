# Proposal

## Why

Ghostship already provisions Academy personas as named KiroCrew members. It records copied personas as enrolled even when their standing thread fails to open, and dispatch constructs the thread key from the role name. KiroCrew can return a store-specific key for a Bot using private memory. Ghostship needs verified bindings before adopting that feature safely.

## What Changes

- Reconcile each deployed role with its existing named Bot and persist the standing thread returned by KiroCrew.
- Route member dispatch and Captain through verified bindings while preserving headless dispatch and the existing retained-task lifecycle.
- Pilot one reviewer on pinned KiroCrew 0.14.2 and 0.15.0-rc.5. Evaluate private memory and native report reads as opt-in experiments after continuity passes.

## Capabilities

### New Capabilities

### Modified Capabilities

- `crew-lifecycle/member-enrollment` records verified Bot bindings and defines reconciliation and pilot memory behavior.
- `task-orchestration/dispatch` uses verified bindings for single and batch dispatch.

## Impact

Crew provisioning, wake and restart, the crew registry, dispatch, Captain, and compatibility testing. Academy continues to supply role templates. Ghostship continues to own retained tasks and schedules.
