# Spec Delta

## MODIFIED Requirements

### Requirement: Base-image pin tracks the target KiroCrew gateway version

The admission build and shipped configuration SHALL default to the verified KiroCrew `0.14.1` multi-architecture digest. Before release, maintainers SHALL inspect the stable image, verify its bundled Kiro CLI and seed schema, review changed runtime defaults, evaluate the headless gateway and Crew API, and smoke test fresh crews. The `KC_BASE_IMAGE` comment SHALL record the gateway version, CLI version, digest, and verification date.

#### Scenario: operator builds with the default base image
- **WHEN** an operator builds the crew image without overriding the base-image selection
- **THEN** the admission image builds from the pinned KiroCrew gateway version
- **AND** the resulting crew runs that gateway version.

#### Scenario: build definition and configuration default stay in sync
- **WHEN** the base-image pin is changed in the build definition
- **THEN** the configuration default SHALL be updated to the same value in the same change
- **AND** a plain build with no override and an install build resolve to the identical base image.

#### Scenario: pin prefers an immutable reference
- **WHEN** the target gateway version is published both as a floating tag and as an immutable digest
- **THEN** the pin SHOULD use the immutable digest
- **SO THAT** a later rebuild cannot float onto a different published image without an explicit change.

#### Scenario: operator builds with an explicit base-image override
- **WHEN** an operator explicitly overrides `KC_BASE_IMAGE` after this change is applied
- **THEN** that build uses the explicit override
- **AND** a build without an override continues to use the pinned default.

#### Scenario: release uses the verified stable pin
- **WHEN** a Ghostship release targeting KiroCrew 0.14.1 is prepared
- **THEN** the `KC_BASE_IMAGE` default names the verified stable `0.14.1` index digest
- **AND** image inspection, seed verification and fresh-crew smoke checks have passed against that image.

#### Scenario: multi-architecture candidate is verified
- **WHEN** a new multi-architecture base-image digest is selected
- **THEN** maintainers record its index and supported architecture manifest digests
- **AND** verify the bundled Kiro CLI and initialized database schema on each supported architecture.

#### Scenario: login containers use the pinned image
- **WHEN** an operator runs a backend login after this change is applied
- **THEN** the ephemeral login container runs the same pinned KiroCrew image as new crews
- **AND** the Kiro CLI that captures the kiro credential is the image's bundled version.

## ADDED Requirements

### Requirement: New KiroCrew gateway modes are adoption-gated

Before release, maintainers SHALL test the v0.14.1 headless gateway and Crew API on disposable crews. Ghostship SHALL change its gateway startup or API path only when compatibility passes and a concrete operational benefit is demonstrated.

#### Scenario: Headless path passes compatibility checks and provides a benefit
- **WHEN** the headless gateway and Crew API pass startup, proxy, authentication, health, dispatch, streaming, approval, and persistence checks and demonstrate an operational benefit
- **THEN** maintainers SHALL record the adoption decision and, if adopting the headless path, SHALL update the affected transport contract.

#### Scenario: Headless path fails or provides no demonstrated benefit
- **WHEN** the headless gateway or Crew API is incompatible with a required flow or provides no demonstrated operational benefit
- **THEN** Ghostship retains its existing gateway startup and API path and records the evaluation outcome.

#### Scenario: Headless listener is loopback-only
- **WHEN** the candidate headless gateway binds only to loopback inside the crew container
- **THEN** Ghostship SHALL retain the current gateway path because the transport runs in a separate container
- **AND** maintainers SHALL record that the remaining headless API and performance matrix was not run because the required proxy boundary already fails.

### Requirement: MCP backends are not shared and Playwright stays direct

Ghostship SHALL explicitly disable KiroCrew 0.14.1 MCP backend sharing in each crew's generated configuration. Playwright SHALL remain direct in the native harness configuration instead of being routed through KiroCrew's MCP gateway. Academy SHALL continue to materialize only the composition and persona MCP servers declared for each agent. The crew container remains the isolation boundary.

#### Scenario: fresh crew does not share MCP backends
- **WHEN** Ghostship applies the v0.14.1 crew configuration
- **THEN** `mcp_gateway.enabled` is explicitly `false`
- **AND** `mcp_gateway.stub_overrides.playwright` is explicitly `false`
- **AND** each agent receives only the MCP servers selected by its composition and persona declarations
- **AND** Playwright is not routed through the gateway backend sandbox.

#### Scenario: KiroCrew memory defaults remain crew-local
- **WHEN** v0.14.1 enables full memory context for a subagent
- **THEN** that context remains in the same crew's KiroCrew home volume
- **AND** no memory state is shared with another crew.

### Requirement: Inconclusive sandbox probes do not deny authenticated Kiro dispatch

Ghostship SHALL treat a KiroCrew prerequisite result that is unauthenticated only because its sandbox is unavailable as unknown, not as confirmed sign-out. A confirmed unauthenticated result without a sandbox failure SHALL continue to block dispatch.

#### Scenario: sandbox prevents a conclusive sign-in probe
- **WHEN** the prerequisite API reports `authenticated: false` and `sandbox_unavailable: true`
- **THEN** Ghostship treats the probe as inconclusive instead of caching a confirmed sign-out
- **AND** Ghostship allows the real dispatch request to determine whether the stored Kiro credential works.

#### Scenario: KiroCrew confirms the crew is signed out
- **WHEN** the prerequisite API reports `authenticated: false` without `sandbox_unavailable`
- **THEN** Ghostship records confirmed sign-out and blocks dispatch with the login guidance.
