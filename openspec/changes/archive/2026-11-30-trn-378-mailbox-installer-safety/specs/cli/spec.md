# Spec Delta

## ADDED Requirements

### Requirement: Install and setup accept API keys without command-line disclosure
The install and setup commands SHALL provide stdin-based API-key input and SHALL NOT print the supplied secret in output or diagnostics. Client-only installation SHALL pass the key to setup through stdin, not child-process arguments. Existing literal `--api-key` forms SHALL remain available for compatibility.

#### Scenario: API key is supplied through standard input
- **WHEN** the install or setup command is invoked with `--api-key-stdin` and a key is supplied on standard input
- **THEN** the command uses the key without placing it in its process arguments or output

#### Scenario: Client-only installation forwards an API key
- **WHEN** client-only installation receives a key through stdin
- **THEN** setup receives the key through its stdin and the key does not appear in the setup process arguments

#### Scenario: Legacy literal API-key flag is used
- **WHEN** an existing script invokes install or setup with `--api-key <key>`
- **THEN** the command remains compatible and no output or diagnostic includes the key value

### Requirement: Interactive API-key entry is optional and non-echoing
The interactive installer SHALL offer a deliberate optional API-key entry using hidden input. Declining or entering an empty value SHALL leave the existing configuration and authentication policy unchanged.

#### Scenario: Operator chooses to enter an API key interactively
- **WHEN** an operator opts to set an API key in the interactive installer
- **THEN** the value is accepted without echoing it or placing it in process arguments

#### Scenario: Operator declines interactive API-key entry
- **WHEN** an operator declines or leaves the optional API-key entry empty
- **THEN** the installer preserves the existing configuration resolution and external-bind validation behavior
