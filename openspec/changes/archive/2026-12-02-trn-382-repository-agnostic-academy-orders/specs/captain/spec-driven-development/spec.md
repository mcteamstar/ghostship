# Spec Delta

## ADDED Requirements

### Requirement: The built-in SDD order derives repository paths from the active checkout

The `sdd` template SHALL derive the active checkout, change worktrees, and merge location from the current execution context and Git metadata. It SHALL NOT assume a fixed checkout path or repository layout. If the active repository cannot be resolved unambiguously, Raven SHALL stop reconciliation and report the issue to the Admiral.

#### Scenario: Multi-change worktrees derive from the active checkout

- **WHEN** Raven enters multi-change mode in a checkout with a repository-specific location
- **THEN** it resolves that checkout's root and derives worktree paths from it
- **AND** it passes the recorded paths to the dispatched persona

#### Scenario: Checkout cannot be resolved

- **WHEN** the current repository or an existing worktree cannot be resolved unambiguously
- **THEN** Raven stops reconciliation and reports the missing information to the Admiral

### Requirement: The built-in SDD order discovers verification commands from the target repository

Before reconciliation, Ghost SHALL inspect the target repository's guidance, project metadata, manifests, and CI configuration to identify documented verification commands applicable to the affected work. If no reliable command can be identified, or the applicable command is ambiguous, Raven SHALL stop reconciliation and report the evidence and missing decision to the Admiral without guessing a command or claiming success.

#### Scenario: Reconciliation verifies a repository with a different test runner

- **WHEN** all named changes are archived in a target repository whose documented verification command differs from Ghostship's
- **THEN** Ghost identifies the command documented by that repository for the affected work

#### Scenario: Reconciliation cannot determine a verification command

- **WHEN** repository guidance and metadata do not identify a reliable verification command
- **THEN** Raven stops reconciliation and reports the missing information to the Admiral
- **AND** Raven does not invent a command or claim that tests passed

### Requirement: The built-in SDD order runs the discovered verification commands

Ghost SHALL run the discovered verification commands after merging. After conflict resolution, Ghost SHALL rerun the same commands. Reconciliation SHALL be reported as successful only when the latest required verification run succeeds.

#### Scenario: Conflict resolution requires another verification run

- **WHEN** Ghost resolves merge conflicts during reconciliation
- **THEN** Ghost reruns the same repository-documented verification commands before reporting success
