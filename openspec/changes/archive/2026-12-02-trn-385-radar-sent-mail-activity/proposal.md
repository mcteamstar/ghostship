# Proposal

## Why

Radar's fleet-level active-task count is always zero because the five-second fleet payload intentionally omits live task data. Crew-originated internal mail is already retained in each crew's Maildir and provides a useful, backend-independent signal of crew activity.

## What Changes

- Replace the fleet-level active-task count with a total count of unique crew-sent mail messages and a cumulative sparkline for the trailing hour.
- Add a protected, read-only mail activity summary API that provides counts and minute buckets without returning subjects or message bodies.
- Keep activity reads independent of the five-second registry-only fleet poll and preserve support for stopped crews without waking them.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `transport/radar-ui`: show crew mail totals and a trailing-hour activity sparkline in the fleet list and cards.
- `transport/radar`: proxy the mail activity summary through Radar's authenticated browser API.
- `transport/internal-fleet-api`: expose a transport-secret-protected, read-only mail activity summary without changing the registry-only contract of `GET /internal/crews`.

## Impact

Affected areas include Transport mailbox aggregation and internal routes, Radar's proxy API and refresh lifecycle, the fleet list and card UI, related styles and API types, tests, and Radar/Transport documentation. Activity is derived from existing internal crew mail and will expose aggregate counts only.
