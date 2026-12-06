# Design

## Context

The current KiroCrew image pin is shared by `crews/_base/admission/Containerfile` and `transport/config.py`; Kiro login containers use the same configured image. The graduation layer pre-seeds the Kiro CLI database. KiroCrew 0.14.1 includes the 0.14.0 headless gateway and Crew API, changes to MCP sharing defaults, and resume behavior for interrupted turns. Its hot patch reduces startup timeouts, orders the readiness MCP server first, and preserves KiroCrew tools across MCP broker restarts. See the [0.14.1 release notes](https://github.com/kirodotdev/KiroCrew/releases/tag/v0.14.1) and [0.13.1-to-0.14.1 comparison](https://github.com/kirodotdev/KiroCrew/compare/v0.13.1...v0.14.1).

The earlier 0.14.0 Corsair wake failure was not caused by a stale host Identity Center credential. KiroCrew's prerequisite endpoint reported `sandbox_unavailable` because rootless Podman could not apply a read-only mask to `/home/kirocrew/.kiro/crew/scratch`; at the same time, `kiro-cli whoami` still found the injected identity. Ghostship had treated that inconclusive sandbox probe as confirmed sign-out. The transport now treats it as unknown, replaces stale negative cache entries, and checks sign-in after the final post-injection gateway restart. On Corsair, a stop/wake dispatch and a continuation of a pre-stop task succeeded without refreshing host credentials.

## Goals / Non-Goals

**Goals:** Make the new image pin reproducible; ensure the seeded Kiro CLI database, authentication, configured access boundaries, and existing crew lifecycle keep working; make an evidence-based headless adoption decision.

**Non-Goals:** Adopt Bot identities, Bot goals, or Bot-targeted schedules (TRN-383); recreate or upgrade existing crew containers or home volumes as part of the image-default change.

## Decisions

- **Use an immutable multi-architecture digest.** Verify the published index, amd64 and arm64 manifests, image labels, and bundled CLI before changing defaults. Keep the Containerfile and transport default aligned; preserve the `KC_BASE_IMAGE` override.
- **Treat the database seed as a release gate.** Initialize the candidate image on both supported architectures and compare its migration rows, tables, and indexes with `seed_kiro_db.py`. Change the seed and tests only if the measured schema differs.
- **Retain the current gateway path.** KiroCrew 0.14.1's `kirocrew gateway --help` states that `--headless` listens on loopback only. Ghostship's transport is in a separate container and needs a cross-container gateway endpoint, so headless fails a required proxy boundary. Do not run the remaining headless API matrix or compare its startup and idle-memory figures after that incompatibility is established. The live 0.14.1 Crew API path passed Corsair health, launch, dispatch/pickup, supply/evac, dashboard proxy, and steer checks. API-key-gated checks and the opt-in device-auth cycle were skipped.
- **Disable MCP backend sharing and keep Playwright direct.** KiroCrew 0.14.1 turns sharing on by default, so set `mcp_gateway.enabled` explicitly to `false`. Also set `mcp_gateway.stub_overrides.playwright` to `false`; disabling sharing alone does not keep Playwright out of the gateway's separate backend sandbox. Rootless Podman cannot seal the masked scratch directory read-only, which made the gateway-launched Playwright process exit before Chromium started. Keep Academy's per-agent server declarations; the outer crew container remains the isolation boundary. KiroCrew's full subagent-memory default stays local to the same crew.
- **Do not test MCP broker restarts on this path.** Backend sharing is explicitly disabled and Playwright is direct, so there is no KiroCrew shared-backend broker in Ghostship's effective config to restart. Verify those config values and direct Playwright operation instead.
- **Validate with disposable crews.** New crews receive the new default. Existing crew images and home volumes stay untouched; rollback must pair a compatible image and seed.
- **Treat sandbox-unavailable sign-in probes as inconclusive.** A probe that cannot establish its sandbox does not prove that Kiro CLI is signed out. Record sign-in as unknown and allow the real authenticated dispatch to decide; retain the denial for a confirmed signed-out result.

## Risks / Trade-offs

- **The release tag resolves to the wrong architecture digest or CLI** → Inspect the image index and both manifests, and record their evidence before changing the pin.
- **The database seed misses a migration or schema change** → Compare initialized databases on both architectures and run seed plus auth-injection tests against the candidate.
- **Headless mode changes route or session behavior** → Exercise all required gateway and Crew API flows with disposable data; retain the current path if any required flow fails or no benefit is demonstrated.
- **KiroCrew may change gateway defaults again** → Pin both `mcp_gateway.enabled` and Playwright's `stub_overrides` explicitly in `config.local.json` so fresh crews retain the tested routing behavior.
- **Rollback opens state written by a newer CLI** → Keep existing volumes untouched and use disposable candidate data. The previous 0.13.1 image's Kiro CLI read the 0.14.1 test home read-only with `kiro-cli whoami` exiting successfully; the candidate and rollback images use the same verified database schema and seed.

## Migration Plan

1. Resolve the stable v0.14.1 index and architecture digests, inspect image labels and CLI versions, compare database schemas, and review the tagged source changes used by Ghostship.
2. Update the admission pin and transport default together; adjust the seed only if the inspected schema requires it. Update dependency records, documentation, changelog, and the crew-image spec with verified results.
3. Build and validate disposable fresh crews on Corsair for authentication, dispatch/pickup, member-thread history, stop/wake/resume, persistent data, and per-crew home isolation. Verify backend sharing is disabled and Playwright starts directly. Retain the current gateway because the headless listener is loopback-only.
4. Deploy the candidate to Corsair as approved. Leave existing crews and volumes intact; keep Carrier unchanged. Verify the previous 0.13.1 image can read the disposable candidate home with its Kiro CLI before recording the rollback path.
