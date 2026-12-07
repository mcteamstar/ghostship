# Proposal

## Why

Corsair had only 487 MB free in its Podman VM despite having zero running crews. Launch and Radar report memory pressure today, but operators lack an equivalent disk reading when Podman operations fail.

## What Changes

- Report available Podman storage in launch results and fleet status, including when launch fails and a reading is available.
- Show Free disk in Radar beside Free memory.
- Keep reporting independent of launch admission and cleanup policy.

## Capabilities

### New Capabilities

### Modified Capabilities

- `crew-lifecycle/capacity`: Report available Podman storage on launch.
- `transport/fleet-overview`: Expose the same reading in fleet status.
- `transport/radar-ui`: Render that reading in the fleet summary.

## Impact

Podman system info, Ghostship launch and fleet responses, Radar fleet summary, tests, and operator docs. No changes to disk thresholds or automatic cleanup.
