# Spec Delta — installation/crew-images

## MODIFIED Requirements

### Requirement: Base-image pin tracks the target KiroCrew gateway version

The admission build and shipped configuration SHALL default to the verified
KiroCrew `0.17.0` multi-architecture index digest. Before release, maintainers
SHALL inspect the stable image, verify its `org.opencontainers.image.version`
and `org.opencontainers.image.revision` labels and the bundled KAS engine pin
(version and manifest sha256), review changed runtime defaults, verify Codex
sandbox compatibility on supported rootless Podman hosts with SELinux
enforcing, and smoke test fresh crews. The `KC_BASE_IMAGE` comment SHALL
record the gateway version, digest, and verification date.

#### Scenario: operator builds with the default base image
- **WHEN** an operator builds the crew image without overriding the base-image selection
- **THEN** the resulting image is based on KiroCrew v0.17.0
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
- **WHEN** a Ghostship release targeting KiroCrew 0.17.0 is prepared
- **THEN** the `KC_BASE_IMAGE` default names the verified stable `0.17.0` index digest
- **AND** image inspection, KAS-pin verification, Codex sandbox verification, and fresh-crew smoke checks have passed against that image.

#### Scenario: multi-architecture candidate is verified
- **WHEN** a new multi-architecture base-image digest is selected
- **THEN** maintainers record its index and supported architecture manifest digests
- **AND** verify the version/revision labels and the KAS engine pin on each supported architecture.

#### Scenario: login containers use the pinned image
- **WHEN** an operator runs a kiro backend login after this change is applied
- **THEN** the ephemeral login container runs the same pinned KiroCrew image as new crews
- **AND** the sign-in it completes is a KiroCrew (KAS) sign-in, not a kiro-cli sign-in.

#### Scenario: Codex shell skips its nested sandbox on the supported container policy
- **WHEN** a fresh Codex crew starts on rootless Podman
- **THEN** Crew writes `mode=read-only` at Codex session start (research B4), and a Codex shell command executes successfully
- **AND** KiroCrew's Codex floor patch permits `agent.sandbox=off` only for Codex
- **AND** the crew home credentials are accessible to Codex within the rootless container.
- **AND** the crew container remains rootless with its existing mounts, seccomp policy, and capability restrictions.

#### Scenario: Codex shell cannot create a nested sandbox
- **WHEN** Codex starts a shell command inside a rootless Podman crew container
- **THEN** Codex does not attempt to create its own bubblewrap sandbox
- **AND** the command runs within the Podman crew container restrictions with access to the crew home.

### Requirement: Inconclusive sandbox probes do not deny authenticated Kiro dispatch

Ghostship SHALL gate kiro-backend dispatch on the crew gateway's KAS sign-in
state, not on the `authenticated` field of the `GET /api/kiro-prerequisite`
result: on KiroCrew 0.17.0 that field reflects the removed kiro-cli probe and
cannot observe KAS sign-in, so it SHALL NOT be consulted. For a crew whose
stored kiro credential is a sign-in method, the gate SHALL read the gateway's
KAS sign-in status: a usable stored identity allows dispatch; a vault holding
no identity is a confirmed sign-out; a gateway that cannot answer is unknown,
not a confirmed sign-out. For a crew whose stored credential is an api-key,
the presence of the stored key SHALL satisfy the gate without a gateway call.
An actual dispatch that fails with a known authentication failure SHALL
continue to be recorded and to block dispatch with the login guidance.

#### Scenario: KAS sign-in status reports a usable identity
- **WHEN** the crew gateway's KAS sign-in status reports a usable stored identity for a kiro-backend crew
- **THEN** Ghostship records the crew as signed in and allows dispatch

#### Scenario: KAS vault holds no identity
- **WHEN** the crew gateway's KAS sign-in status reports no stored identity and the crew's stored kiro credential is a sign-in method
- **THEN** Ghostship records a confirmed sign-out and blocks dispatch with the login guidance

#### Scenario: the crew gateway cannot answer the sign-in status
- **WHEN** the KAS sign-in status call fails (gateway unreachable, unauthorized, or server error)
- **THEN** Ghostship treats the probe as inconclusive instead of caching a confirmed sign-out
- **AND** Ghostship allows the real dispatch request to determine whether the stored Kiro credential works.

#### Scenario: sandbox prevents a conclusive sign-in probe
- **WHEN** the crew's sign-in status cannot be established conclusively because its sandbox is unavailable and the gateway cannot answer the sign-in status call
- **THEN** Ghostship treats the probe as inconclusive instead of caching a confirmed sign-out, without reading the prerequisite endpoint's `sandbox_unavailable` field
- **AND** Ghostship allows the real dispatch request to determine whether the stored Kiro credential works.

#### Scenario: api-key credential satisfies the gate without a gateway call
- **WHEN** a kiro-backend crew's stored credential method is `api-key` and the key is stored
- **THEN** the dispatch gate allows dispatch without consulting the gateway's sign-in status

#### Scenario: KiroCrew confirms the crew is signed out
- **WHEN** a dispatch or readiness check reports a confirmed sign-out for the kiro backend
- **THEN** Ghostship records confirmed sign-out and blocks dispatch with the login guidance.

#### Scenario: dispatch fails with a known authentication marker
- **WHEN** a spawn to a kiro-backend crew fails and the error matches a known authentication failure marker
- **THEN** Ghostship records the authentication failure and blocks further kiro dispatch with the login guidance.

## REMOVED Requirements

### Requirement: kiro-cli DB seed matches the base-image migration schema

**Reason:** KiroCrew 0.17.0 removes kiro-cli from the base image entirely; the
image carries no kiro-cli and no kiro-cli SQLite database, so there is no
migration schema for the seed to match and no auth-injection step that reads
it. The requirement is unsatisfiable as written.

**Migration:** Delete `crews/_base/graduation/seed_kiro_db.py`, its
graduation-Containerfile step, the matching admission-Containerfile note, and
the seed schema test. Nothing replaces the seed: the KiroCrew gateway seeds
its own data home at first run, and the KAS sign-in vault is created lazily
at first sign-in. Kiro credentials are now delivered as the KAS vault bundle
(see the `auth/crew-credentials` delta). The TRN-431 pending item "runtime
seed/schema confirmation" is superseded by this removal.
