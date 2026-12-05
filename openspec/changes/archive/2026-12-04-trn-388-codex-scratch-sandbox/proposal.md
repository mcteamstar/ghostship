# Proposal

## Why

On Corsair, KiroCrew 0.14.1 could mount the scratch mask but could not seal it read-only under rootless Podman with SELinux enforcing. Codex aborted before ACP initialization. Ghostship needs to preserve both the isolation and the ability to start a Codex task under that runtime policy.

## What Changes

- Keep KiroCrew's inner sandbox required for Codex and describe the backend-specific configuration in one place.
- Specify that the scratch root is read-only, the agent's assigned scratch directory is writable, sibling scratch data is hidden, and the gateway signing key stays protected. A failed required seal blocks startup.
- Record the crew image compatibility fix and the requirement to review patch drift when upgrading KiroCrew.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `crew-lifecycle/configuration` — State which backends use the inner sandbox and which configuration Codex requires.
- `crew-lifecycle/governance` — Define the Codex scratch and gateway signing key isolation contract.
- `installation` — Remove the conflicting sandbox rule from the legacy KiroCrew configuration requirement.
- `installation/crew-images` — Require the built image to establish these seals on rootless Podman with SELinux enforcing and report drift in a local compatibility patch.

## Impact

The image build extends the compatibility patch added for TRN-312. The existing Codex sandbox integration test covers scratch isolation and failed seal handling, and a fresh Corsair crew exercised the fix through normal dispatch and pickup. TRN-384 tracks the KiroCrew 0.14.1 upgrade. Backend credentials, ACP package versions, and rollout to Carrier are outside this change.
