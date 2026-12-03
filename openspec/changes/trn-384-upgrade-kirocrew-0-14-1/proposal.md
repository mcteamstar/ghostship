# Proposal

## Why

Ghostship is upgrading from KiroCrew 0.13.1. Stable 0.14.1 includes the 0.14.0 headless gateway and Crew API, runtime-default changes, and a hot patch for startup readiness and MCP broker recovery. Pin 0.14.1 after verifying the image and confirming Ghostship's authentication, task continuity, persistence, and per-crew access boundaries.

## What Changes

- Pin the verified stable 0.14.1 multi-architecture image digest in the admission build and transport default while preserving `KC_BASE_IMAGE` overrides.
- Verify the bundled Kiro CLI and the initialized database schema on amd64 and arm64; update the seed only when the candidate image's migrations or schema require it.
- Review the tagged release changes that intersect Ghostship's startup, authentication, task streaming and approval, resume, schedule, shared-MCP, and memory-context paths. Recheck startup/readiness and broker restart/session continuity fixes against the 0.14.0 Corsair observations.
- Explicitly disable KiroCrew's MCP backend sharing and keep Playwright direct in the native harness config. KiroCrew's shared-backend sandbox cannot seal masked paths under rootless Podman; the crew container remains the isolation boundary.
- Exercise the headless gateway and Crew API in disposable crews and decide from compatibility and measured benefit whether Ghostship should use that path. Keep Bot identity and Bot-targeted scheduling adoption in TRN-383.
- Update dependency records, documentation, changelog, and the crew-image requirements with verified results; validate the candidate on Corsair and Carrier without recreating existing crews.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `installation/crew-images`: advance the supported KiroCrew pin to 0.14.1 and require release-specific image, CLI, database-seed, runtime-default, and fresh-crew verification.

## Impact

The KiroCrew image pin in `crews/_base/admission/Containerfile` and `transport/config.py`, the graduation database seed and tests if the schema changed, `dependencies.yaml`, runtime documentation, changelog, and `installation/crew-images`. If the headless path is adopted, transport gateway integration and its API-auth requirements may also change. Existing crew data and Bot lifecycle behavior remain outside the rollout.
