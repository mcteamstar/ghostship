## ADDED Requirements

### Requirement: Credential migration and login startup preserve consistent state

Ghostship SHALL migrate legacy credentials only when it can do so without replacing a newer profile. If ephemeral login startup fails after creation, it SHALL attempt to remove the container and expose any residual cleanup failure without exposing credentials.

#### Scenario: Login writes a new default during migration
- **WHEN** A concurrent login stores a default profile while migration is considering a legacy credential
- **THEN** The new credential remains selected and migration cannot overwrite it

#### Scenario: Ephemeral login container fails to start
- **WHEN** Container creation succeeds but startup fails
- **THEN** Ghostship clears the pending flow, attempts to remove the created container, and reports any residual cleanup failure
