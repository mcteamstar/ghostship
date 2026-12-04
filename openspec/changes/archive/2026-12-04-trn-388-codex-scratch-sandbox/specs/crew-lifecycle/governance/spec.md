# Spec Delta

## ADDED Requirements

### Requirement: Codex scratch access is confined to assigned directories

The inner sandbox SHALL mask the underlying KiroCrew scratch tree and expose only scratch directories assigned to the session. The masked root SHALL be read-only and the assigned directories SHALL remain writable. Writes elsewhere in the masked scratch tree SHALL fail instead of landing in disposable storage.

#### Scenario: A Codex session receives a private scratch directory
- **WHEN** a Codex session runs with an assigned scratch directory and a sibling scratch directory exists on disk
- **THEN** the session can write to its assigned directory and the written file survives the sandbox process exit
- **AND** the session cannot see the sibling directory through the masked scratch tree
- **AND** a write directly to the scratch root fails with a read-only filesystem error

### Requirement: The gateway signing key stays sealed from Codex

The inner sandbox SHALL hide KiroCrew's gateway signing key behind an unreadable and read-only mask. The agent SHALL be unable to read or write the key or change the mask's permissions to reveal data.

#### Scenario: A Codex session accesses the masked signing key
- **WHEN** the gateway signing key exists and a Codex session starts
- **THEN** attempts by the session to read, overwrite or change permissions on the masked path fail
- **AND** the underlying key retains its original contents

### Requirement: Codex startup stops on required seal failure

KiroCrew SHALL refuse to start the Codex agent if the inner sandbox cannot establish a required signing key or scratch directory seal. The failure SHALL identify the seal that could not be established.

#### Scenario: The runtime refuses a required seal
- **WHEN** applying either of the required read-only seals fails
- **THEN** the launcher reports the failing seal and exits before starting the agent process
