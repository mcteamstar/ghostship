## ADDED Requirements

### Requirement: Launch reports Podman storage capacity

Ghostship SHALL report `podman_disk_available_bytes` as a nonnegative integer or null on launch responses that reach Podman handling. It SHALL measure the storage backing Podman's graph root as seen by the configured Podman server. The measurement SHALL be bounded and best effort and SHALL NOT determine whether a launch can proceed.

#### Scenario: Podman runs in a dedicated VM
- **WHEN** a launch targets Podman inside a macOS VM
- **THEN** the response reports the guest storage reading rather than the macOS host filesystem

#### Scenario: Podman refuses a launch
- **WHEN** launch encounters a Podman error and a disk reading is available
- **THEN** the response preserves the original error and includes the disk reading

#### Scenario: Disk metrics are unavailable
- **WHEN** the Podman response is missing, malformed, or too slow
- **THEN** the disk field is null and the measurement does not change the launch result
