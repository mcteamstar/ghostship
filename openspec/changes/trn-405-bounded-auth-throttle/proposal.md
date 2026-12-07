# Proposal

## Why

The failed-auth throttle expires entries only on the current key, unlike the separate bounded request limiter.

## What Changes

- Bound Ghostship failed-auth throttle state.
- Add focused verification for the cross-checked Indy findings.

## Capabilities

### New Capabilities

### Modified Capabilities

- `transport/rate-limiting`: Failed authentication tracking uses bounded state.

## Impact

Existing capabilities and their implementation or regression coverage. Tracked by TRN-405.
