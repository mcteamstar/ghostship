# Spec Delta — crew-lifecycle/governance

## MODIFIED Requirements

### Requirement: Numeric config fields are bounds-enforced in KiroCrew 0.4.0

`_patch_crew_config` SHALL write the four bounded numeric fields (`spawn_min_memory_gb`, `resource_pressure_gb`, `resource_critical_gb`, `subagent_timeout_secs`) only within the gateway's limits; invalid values SHALL return 4xx instead of being clamped, and configured ranges SHALL be audited. `subagent_max_turns` is retired in KiroCrew 0.17.0 and is no longer among the written fields.

#### Scenario: Numeric field within bounds is accepted
- **WHEN** `_patch_crew_config` writes a numeric field whose value falls within
  the gateway's allowed range
- **THEN** the gateway accepts the config and the crew starts normally

#### Scenario: Out-of-bounds value surfaces a clear error
- **WHEN** `_patch_crew_config` attempts to write a numeric field value outside
  the gateway's enforced range
- **THEN** the gateway rejects the request with a 4xx response, and the
  transport logs the rejection before proceeding with crew teardown

#### Scenario: Retired field is not written
- **WHEN** `_patch_crew_config` generates a crew config for a KiroCrew 0.17.1
  base image
- **THEN** the config contains none of the four bounded fields out of range and no `subagent_max_turns` key
