
## ADDED Requirements

### Requirement: Required integration coverage cannot silently skip

The supported CI workflow SHALL run representative live transport behavior against a provisioned or isolated stack. The Codex sandbox lane SHALL use a Codex-enabled image and SHALL fail if it cannot execute its Codex-specific assertion.

#### Scenario: The Codex toolchain is absent from the CI image
- **WHEN** the required Codex sandbox CI check runs without a usable Codex CLI
- **THEN** the check reports a failure naming the missing prerequisite
