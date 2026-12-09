# Proposal

## Why

KiroCrew hides unused Bots in its default roster. Operators need to find the deployed Bots and open their existing threads from Radar before sending a task.

## What Changes

- Show roster entries, enrollment readiness and thread links when a crew has an allocated dashboard.
- Show saved enrollment for sleeping crews and optional live status from healthy gateways. Opening a thread is an explicit action through the existing Portal route.

## Capabilities

### New Capabilities

### Modified Capabilities

- `transport/radar` — A Portal-authenticated per-crew Bot roster derived from verified enrollment.
- `transport/radar-ui` — Bot discovery and thread links in the crew inspector.

## Impact

ga-radar crew inspector, Portal routing and transport crew detail.
