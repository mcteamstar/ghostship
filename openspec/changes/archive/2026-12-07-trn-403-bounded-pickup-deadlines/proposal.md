# Proposal

## Why

Pickup starts timing after mailbox I/O and does not pass the remaining budget through downstream calls.

## What Changes

- Enforce pickup deadlines across gateway and mailbox calls.
- Add focused verification for the cross-checked Indy findings.

## Capabilities

### New Capabilities

### Modified Capabilities

- `task-orchestration/pickup`: Pickup polling applies one end-to-end deadline.

## Impact

Existing capabilities and their implementation or regression coverage. Tracked by TRN-403.
