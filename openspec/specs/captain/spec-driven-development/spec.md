# captain/spec-driven-development Specification

## Purpose

Defines Captain's built-in spec-driven development standing order.

## Requirements

### Requirement: The built-in SDD template preserves the OpenSpec lifecycle discipline

The `sdd` template SHALL direct Raven through planning, implementation, independent review, and archive, escalate after one unsuccessful fix/re-review cycle, and verify archive state directly.

#### Scenario: Planning incomplete
- **WHEN** a check-in following the `"sdd"` template finds the named change's proposal, design, specs, or tasks artifact not yet done
- **THEN** Raven dispatches Spectre to continue proposing or updating the change, and takes no other dispatching action that check-in

#### Scenario: Unchecked tasks
- **WHEN** a check-in following the `"sdd"` template finds planning complete and at least one unchecked item in `tasks.md`
- **THEN** Raven dispatches Ghost to implement the change's remaining tasks

#### Scenario: Implementation complete, no review yet
- **WHEN** a check-in following the `"sdd"` template finds every `tasks.md` item checked and no review recorded since the last implementation dispatch
- **THEN** Raven dispatches Banshee to independently review the implementation

#### Scenario: Review clean
- **WHEN** Banshee's review reports no unresolved findings
- **THEN** Raven dispatches Reaper to sync specs and archive the change, and confirms archival by reading OpenSpec state on a later check-in rather than assuming it from the dispatch alone

#### Scenario: Review still finds unresolved issues after one fix cycle
- **WHEN** Banshee's review reports unresolved findings, and this is not the first review cycle for the current implementation
- **THEN** Raven escalates to the Admiral rather than dispatching another review or fix cycle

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
