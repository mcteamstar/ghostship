# Proposal

## Why

A backend-wide endpoint forces all Claude or Codex profiles on a transport to share one inference provider. Operators need hosted and local profiles on the same transport.

## What Changes

- Add optional endpoint and default model settings per named Claude and Codex profile.
- Resolve routing and credentials together across a crew's lifetime.
- Preserve existing backend defaults when profile routing is absent.

## Capabilities

### New Capabilities

### Modified Capabilities

- `auth/launch-profile-selection`: Bind endpoint and model routing to the resolved profile.
- `crew-lifecycle/backend`: Describe the resulting Claude and Codex outbound endpoints.

## Impact

Ghostship configuration, credential flows, crew launch and recovery, model selection, and operator documentation. Supply-specific setup and live verification are tracked separately in TRN-395.
