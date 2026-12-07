# Spec Delta

## ADDED Requirements

### Requirement: Native Banshee enrollment is opt-in and verified

A disposable reviewer pilot SHALL compare native Banshee with the Academy baseline on the same seeded review and SHALL preserve the default enrollment path for other crews.

#### Scenario: Pilot enrollment repeats

- **WHEN** the enrolled pilot is reconciled or restarted
- **THEN** the same Bot ID and history remain accessible and the verified thread key routes retained tasks

#### Scenario: Native identifiers differ from the Academy role

- **WHEN** the pilot Bot ID, gateway member name or slug differs from the Academy role
- **THEN** the pilot verifies the identity and thread in the same crew and gateway context before routing by Academy role
- **AND** an uncorroborated or colliding binding defers pilot dispatch

#### Scenario: Pilot execution paths match the role

- **WHEN** the pilot runs a dashboard turn, retained task and child worker on the seeded review
- **THEN** each uses the expected backend and credential profile, workspace access and role capabilities for that execution path

#### Scenario: Native provisioning lacks parity

- **WHEN** a required ability, approval, workspace or backend behavior cannot be matched
- **THEN** the pilot records the gap and normal Academy routing remains available

#### Scenario: Pilot rolls back

- **WHEN** the original config and saved thread binding are restored
- **THEN** the original thread and its history reopen
