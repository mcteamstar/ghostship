## ADDED Requirements

### Requirement: Radar shows Podman free disk in the fleet summary

Radar SHALL display Free disk alongside available memory in the fleet summary, using the fleet payload's Podman storage reading. It SHALL format byte values in readable units and display Unavailable when the field is null or absent.

#### Scenario: Disk is nearly full
- **WHEN** fleet status reports less than one GiB of available storage, including a measured zero
- **THEN** Radar displays the measured value without rounding a positive reading down to zero

#### Scenario: Older transport or missing measurement
- **WHEN** the fleet response omits the disk field or supplies null
- **THEN** Radar shows Free disk as Unavailable and the rest of the fleet remains usable
