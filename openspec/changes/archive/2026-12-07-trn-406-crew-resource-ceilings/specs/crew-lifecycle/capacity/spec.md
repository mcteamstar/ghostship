## ADDED Requirements

### Requirement: Operators can configure per-crew resource ceilings

Ghostship SHALL accept optional per-crew CPU, memory and PID ceilings and apply configured values at container creation. Invalid or unsupported requested limits SHALL produce a clear failure instead of silently creating an unrestricted crew.

#### Scenario: Limits are configured
- **WHEN** An operator installs with valid crew CPU, memory and PID ceilings
- **THEN** New crew containers receive the requested limits and fleet admission checks still apply

#### Scenario: Limits are omitted or unavailable
- **WHEN** A setting is absent or the platform cannot apply a requested ceiling
- **THEN** Absent settings retain current behavior, and requested unsupported settings are reported clearly
