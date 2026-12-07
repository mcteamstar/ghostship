# Proposal

## Why

A legacy migration can overwrite a fresh default credential. A login failure after container creation can strand the container.

## What Changes

- Protect credential migration and clean up failed login containers.
- Add focused verification for the cross-checked Indy findings.

## Capabilities

### New Capabilities

### Modified Capabilities

- `auth/backend-login`: Credential migration and login startup preserve consistent state.

## Impact

Existing capabilities and their implementation or regression coverage. Tracked by TRN-402.
