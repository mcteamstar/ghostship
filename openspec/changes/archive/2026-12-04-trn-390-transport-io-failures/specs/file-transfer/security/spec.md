# Spec Delta

## ADDED Requirements

### Requirement: File URL signing secret persists without partial writes
Transport SHALL preserve an existing valid signing secret and use private permissions for new persisted secrets. A newly generated secret SHALL become visible at the persistent path only when it is complete.

#### Scenario: New secret is persisted
- **WHEN** Transport creates a file URL signing secret on writable storage
- **THEN** the complete private secret is available on restart and existing signatures remain valid until expiry

#### Scenario: Persistence fails
- **WHEN** creation of a persistent signing secret fails before publication
- **THEN** Transport closes any open file and leaves no partial key at the persistent path
- **AND** it logs the failure without the key value and continues with the existing process-local fallback
