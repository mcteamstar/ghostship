# Proposal

## Why

Ghostship is upgrading from KiroCrew 0.13.1. Stable 0.14.1 includes a headless gateway and Crew API, runtime-default changes, and fixes for startup readiness and MCP broker recovery. Pin 0.14.1 after verifying the image, database seed, Ghostship's live task paths, persistent home data, and per-crew isolation. The headless gateway is loopback-only, so it cannot serve Ghostship's cross-container proxy path; keep the current gateway path.

## What Changes

- Pin the verified stable 0.14.1 multi-architecture image digest in the admission build and transport default while preserving `KC_BASE_IMAGE` overrides.
- Verify the bundled Kiro CLI and the initialized database schema on amd64 and arm64; update the seed only when the candidate image's migrations or schema require it.
- Review the tagged release changes that intersect Ghostship's startup, authentication, task, resume, schedule, shared-MCP, and memory-context paths. Recheck startup/readiness and wake authentication against the 0.14.0 Corsair observation; the rootless sandbox probe was inconclusive even though `kiro-cli` remained signed in.
- Explicitly disable KiroCrew's MCP backend sharing and keep Playwright direct in the native harness config. KiroCrew's shared-backend sandbox cannot seal masked paths under rootless Podman; the crew container remains the isolation boundary.
- Evaluate whether the headless gateway can meet Ghostship's proxy and auth requirements. Retain the existing gateway when a required boundary fails; the loopback-only listener cannot be reached by Ghostship's transport container. Keep Bot identity and Bot-targeted scheduling adoption in TRN-383.
- Update dependency records, documentation, changelog, and the crew-image requirements with verified results; validate disposable crews on Corsair without recreating existing crews or changing Carrier.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `installation/crew-images`: advance the supported KiroCrew pin to 0.14.1 and require release-specific image, CLI, database-seed, runtime-default, and fresh-crew verification.

## Impact

The KiroCrew image pin in `crews/_base/admission/Containerfile` and `transport/config.py`, Kiro sign-in probe handling, lifecycle regression tests, `dependencies.yaml`, runtime documentation, changelog, and `installation/crew-images`. Existing crew data and Bot lifecycle behavior remain outside the rollout.
