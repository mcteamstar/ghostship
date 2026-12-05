# Spec Delta

## MODIFIED Requirements

### Requirement: Credentials resolved at each crew launch

Transport SHALL resolve the backend's active credential at each crew launch. Credential changes SHALL take effect for the next launch without restarting Transport.

#### Scenario: Rotation without restart
- **WHEN** a new claude API key is stored while the transport is running and a claude crew is then launched
- **THEN** the new crew receives the new key, with no transport restart or reinstall

#### Scenario: Logout takes effect at the next launch
- **WHEN** a backend is logged out while one of its crews is running, and a new crew of that backend is then launched
- **THEN** the running crew keeps the credential it already received, and the new crew receives no credential and starts that backend's login instead

#### Scenario: Flow credential refresh applies to matching running crew
- **WHEN** a login-flow credential completes or an operator refreshes a crew assigned to that backend and profile
- **THEN** the current flow credential is injected into that running crew
- **AND** crews assigned to a different backend or profile are not modified

#### Scenario: Changed static credential requires recreation
- **WHEN** a stored static credential or its method changes after a crew container was created
- **THEN** the existing container keeps its launch-time environment and the operator is told that the crew must be recreated with its workspace preserved

#### Scenario: Running crew keeps its launch credential
- **WHEN** a crew is already running and the stored credential changes
- **THEN** the running crew keeps the launch-time credential unless login completion or explicit refresh successfully injects the current flow credential for its recorded backend and profile

#### Scenario: Static credentials change through recreation
- **WHEN** a running crew's static credential is replaced or its credential method changes
- **THEN** the container environment remains fixed and applying the change requires workspace-preserving crew recreation
