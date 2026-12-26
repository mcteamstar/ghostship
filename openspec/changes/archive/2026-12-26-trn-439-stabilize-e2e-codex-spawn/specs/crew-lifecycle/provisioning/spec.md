## ADDED Requirements

### Requirement: Launch waits for built-in agents before reporting ready

After the gateway is ready, `launch` SHALL wait up to 60 seconds for the built-in agent definitions (`kirocrew*.json`) to be present in the crew's agents directory. `launch` SHALL NOT return `status: ready` until those files are present.

If the agent definitions are still missing when the wait ends, the system SHALL tear down the container and both volumes it created, remove any partial registry entry, and return an error.

#### Scenario: Agents appear within the wait
- **WHEN** `launch` starts a crew and the built-in agent files appear within 60 seconds of gateway readiness
- **THEN** `launch` returns `status: ready`

#### Scenario: Agents never appear
- **WHEN** `launch` starts a crew and no built-in agent file appears within 60 seconds of gateway readiness
- **THEN** the system tears down the container and both volumes, leaves no registry entry, and returns an error

#### Scenario: Gateway already ready with agents present
- **WHEN** the built-in agent files are present on the first readiness check
- **THEN** `launch` proceeds without waiting the full 60 seconds
