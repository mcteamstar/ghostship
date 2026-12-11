# registry/durability Delta Spec (TRN-422)

## Changed Requirements

### Requirement: CrewRegistry context manager uses instance path

When `CrewRegistry` is used as a context manager, it SHALL load from and save to
`self._path` (the path supplied to the constructor), not the module-level
`REGISTRY_PATH`.

#### Scenario: Context manager reads from instance path
- **GIVEN** a `CrewRegistry` constructed with a path different from `REGISTRY_PATH`
- **WHEN** the registry is used as a context manager
- **THEN** it loads crew data from the constructor-supplied path, not `REGISTRY_PATH`

#### Scenario: Context manager writes to instance path
- **GIVEN** a `CrewRegistry` constructed with a path different from `REGISTRY_PATH`
- **WHEN** a crew is added inside the context manager
- **THEN** the change is persisted to the constructor-supplied path, not `REGISTRY_PATH`
- **AND** `REGISTRY_PATH` is not modified
