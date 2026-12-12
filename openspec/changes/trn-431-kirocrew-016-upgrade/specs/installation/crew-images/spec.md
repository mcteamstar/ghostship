# Delta spec — installation/crew-images

## Modified Requirements

### Requirement: Base-image pin tracks the target KiroCrew gateway version

The admission build and shipped configuration SHALL default to the verified KiroCrew `0.16.0` multi-architecture digest. Before release, maintainers SHALL inspect the stable image, verify its bundled Kiro CLI and seed schema, review changed runtime defaults, verify Codex sandbox compatibility on supported rootless Podman hosts with SELinux enforcing, and smoke test fresh crews. The `KC_BASE_IMAGE` comment SHALL record the gateway version, CLI version, digest, and verification date.

#### Scenario: operator builds with the default base image
- **WHEN** an operator builds the crew image without overriding the base-image selection
- **THEN** the resulting image is based on KiroCrew v0.16.0

### Requirement: Sandbox compatibility patch drift blocks the image build

While the image carries a local patch for the required sandbox seals, the image build SHALL fail with a reviewable error if an expected upstream block is absent or ambiguous. A base image replacing the patch SHALL pass verification for equivalent sealing behavior. The signing-key seal anchor SHALL be updated to match each base image upgrade.

#### Scenario: An upstream image changes either patched seal
- **WHEN** a candidate base image omits or duplicates an upstream block that the compatibility patch expects
- **THEN** the build fails with a clear error identifying which anchor is missing or ambiguous
