# Proposal

## Why

Carrier Indy is blocked by a 403 IP mismatch when minting an internal gateway session and calling the task list choose different addresses for localhost. Crew-local gateway access should work on IPv4-only, IPv6-only, and dual-stack containers.

## What Changes

- Choose a reachable literal loopback address per crew and pair it with the internal session cookie.
- Use the selected address consistently for minting, validation, and crew-local gateway requests.
- Refresh existing crew sessions during upgrade and recovery without weakening IP binding.

## Capabilities

### New Capabilities

### Modified Capabilities

- `task-orchestration/dispatch`: Specify dual-stack loopback selection and internal session recovery for crew-local gateway requests.

## Impact

Crew launch and wake, internal cookie mint and refresh, Captain credential handoff, and the crew-local spawn helper. External Portal listeners, browser sessions, and proxy trust are outside this change.
