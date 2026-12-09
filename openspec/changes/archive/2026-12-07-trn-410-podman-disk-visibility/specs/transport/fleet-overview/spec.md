## ADDED Requirements

### Requirement: Fleet status includes available Podman storage

The MCP crew list and Radar fleet payload SHALL expose the same `podman_disk_available_bytes` value as launch under the same measurement policy. Zero SHALL mean a measured zero. Null SHALL mean no reading is available.

#### Scenario: Fleet has no active crews
- **WHEN** all crews are stopped and Podman reports available storage
- **THEN** fleet status still reports the disk reading
