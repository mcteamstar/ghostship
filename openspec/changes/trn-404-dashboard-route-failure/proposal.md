# Proposal

## Why

Caddy registration can exhaust retries while launch still advertises a dashboard URL.

## What Changes

- Report dashboard routing failures accurately.
- Add focused verification for the cross-checked Indy findings.

## Capabilities

### New Capabilities

### Modified Capabilities

- `transport/dashboard-provisioning`: Dashboard availability reflects Portal route registration.

- `crew-lifecycle/provisioning`: Make the launch dashboard URL conditional on successful Portal registration.

## Impact

Existing capabilities and their implementation or regression coverage. Tracked by TRN-404.
