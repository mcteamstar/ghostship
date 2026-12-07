# Proposal

## Why

Installer checks sometimes assert copied logic or grep source. The production Transport installs test packages, and the Codex assertion can silently skip in CI.

## What Changes

- Exercise production installer and crew image paths in CI.
- Add focused verification for the cross-checked Indy findings.

## Capabilities

### New Capabilities

### Modified Capabilities

- `testing/installation`: Installer verification exercises real installation decisions.

- `installation/dependencies`: Separate runtime and test dependencies.

- `testing/workflow`: Require representative transport E2E and a Codex-enabled sandbox lane.

## Impact

Existing capabilities and their implementation or regression coverage. Tracked by TRN-407.
