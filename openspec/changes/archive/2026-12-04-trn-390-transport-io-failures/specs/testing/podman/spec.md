# Spec Delta

## ADDED Requirements

### Requirement: stdin exec has a bounded completion path
The Podman stdin exec adapter SHALL bound the socket operation and release its resources on success or failure. It SHALL preserve standard output and nonzero-exit reporting for completed commands.

#### Scenario: Upgrade or response stalls
- **WHEN** Podman stops making progress during the upgrade or attached I/O
- **THEN** the exec fails within its operation deadline, closes the socket, and reports the timeout without exposing stdin data

#### Scenario: Command completes
- **WHEN** an attached command finishes within the deadline
- **THEN** the adapter preserves the existing stdout, demultiplexing, and nonzero-exit behavior
