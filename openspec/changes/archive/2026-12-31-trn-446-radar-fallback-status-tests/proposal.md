# Proposal

## Why

The radar UI falls back to the label "kiro" when a crew has no `acp_backend` (`radar/web/src/App.tsx` lines 216 and 248), and nothing tests that fallback. The transport marks a crew `auth_required` (`transport/monitors.py` line 434), and radar source has no branch for that status. The indy-0170 review found both gaps (L12 and L13). Neither was caused by 0.17.0. This pylon is optional.

## What Changes

- Add a fleet-table test that a crew without `acp_backend` shows the fallback label.
- Add a fleet-table test that a crew reporting `auth_required` shows its status as it does today.
- Decide in the design whether radar should show `auth_required` distinctly. The default is no UI change.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. This change sets `skip_specs: true`.

## Impact

- `radar/web/test/app/fleet-table.test.tsx`, and a new test file if needed
- `radar/web/src/App.tsx` and `radar/web/src/components/Badges.tsx`, only if the design decides on a UI change
