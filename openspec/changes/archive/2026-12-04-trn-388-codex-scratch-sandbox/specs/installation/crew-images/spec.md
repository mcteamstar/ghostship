# Spec Delta

## ADDED Requirements

### Requirement: Codex sandbox seals work with SELinux enforcing

The Codex-enabled crew image SHALL support KiroCrew's required scratch and signing key seals on supported rootless Podman hosts with SELinux enforcing and standard Ghostship container restrictions.

#### Scenario: A fresh Codex crew starts on rootless Podman
- **WHEN** a fresh crew from the built Codex-enabled image starts a Codex task on rootless Podman with SELinux enforcing
- **THEN** the sandbox can apply both required seals and start the Codex runtime without relaxing the container restrictions

### Requirement: Sandbox compatibility patch drift blocks the image build

While the image carries a local patch for the required sandbox seals, the image build SHALL fail with a reviewable error if an expected upstream block is absent or ambiguous. A base image replacing the patch SHALL pass verification for equivalent sealing behavior.

#### Scenario: An upstream image changes either patched seal
- **WHEN** a candidate base image omits or duplicates an upstream block that the compatibility patch expects
- **THEN** the crew image build fails and identifies the affected seal for review
