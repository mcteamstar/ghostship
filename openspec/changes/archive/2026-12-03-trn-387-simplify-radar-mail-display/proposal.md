# Proposal

## Why

The fleet mail stat is visually noisy: it combines a retained total, a one-hour count, a sparkline, and separate freshness copy. Operators only need the retained mail total to scan crew activity.

## What Changes

- Label the fleet mail column `Mail`.
- Show only each crew's retained mail total in List and Cards.
- Remove the sparkline, one-hour count, and separate mail refresh status copy.
- Keep loading and unavailable mail distinct from a successful zero count.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `transport/radar-ui`: simplify the fleet mail total display.

## Impact

Radar's web UI, UI tests, user documentation, and the existing Radar UI spec. The mail activity API and polling behavior remain unchanged.
