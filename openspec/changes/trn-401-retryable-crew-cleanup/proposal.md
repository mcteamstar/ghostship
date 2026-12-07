# Proposal

## Why

A failed cleanup removed Corsair’s registry entry while leaving its container and volumes. Launch can also race with nuke or another launch of the same ID.

## What Changes

- Make crew launch and nuke safe to retry.
- Add focused verification for the cross-checked Indy findings.

## Capabilities

### New Capabilities

### Modified Capabilities

- `crew-lifecycle/provisioning`: Crew resource ownership survives concurrent lifecycle operations.

## Impact

Existing capabilities and their implementation or regression coverage. Tracked by TRN-401.
