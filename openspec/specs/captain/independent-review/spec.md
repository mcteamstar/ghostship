# Spec Delta

## Purpose

The `independent-review` Captain template dispatches isolated reviewers, collects their reports, and sends a consolidated findings report to the Admiral.

## Requirements

### Requirement: independent-review covers five tracks across seven tasks

The `independent-review` order SHALL cover five review tracks: docs completeness (Wraith), security, code quality, test coverage, and privacy (Banshees). It SHALL admit seven isolated tasks sequentially: docs, security, quality, coverage shards A/B/C, and privacy. Raven SHALL record each confirmed task ID before starting the next task. Once admitted, review tasks SHALL be allowed to execute concurrently. Each task SHALL review code without receiving other tasks' scopes or findings.

#### Scenario: Five tracks dispatch seven isolated tasks
- **WHEN** `captain(crew_id=<id>, action="order", template="independent-review")` is sent
- **THEN** Raven starts one Wraith docs task and six Banshee tasks: security, quality, coverage shards A/B/C, and privacy, one at a time, recording each confirmed task ID before starting the next
- **AND** previously admitted reviewer tasks can continue concurrently

#### Scenario: Each review task receives only its assigned scope
- **WHEN** Raven starts any of the seven tasks
- **THEN** its task description identifies only that task's review scope and excludes other tasks' scopes and findings

#### Scenario: Each review task submits a standalone report to raven@localhost
- **WHEN** a reviewer completes its analysis
- **THEN** it mails a self-contained standalone report to `raven@localhost` before its task ends

#### Scenario: Raven waits for all seven task reports before consolidating
- **WHEN** Raven receives a review report
- **THEN** Raven waits for reports from docs, security, quality, coverage shards A/B/C, and privacy before sending the consolidated findings to the Admiral

### Requirement: independent-review consolidates findings and mails admiral@localhost

After receiving all seven task reports, Raven SHALL produce one consolidated findings document for `admiral@localhost`. It SHALL group findings by Critical, High, Medium, Low, and Informational severity; cross-reference overlapping findings; attribute coverage findings to their shard in a Test Coverage section; group privacy findings by the seven scan categories in a Privacy section; and recommend next actions for each finding group.

#### Scenario: Consolidated report sent after all seven task reports arrive
- **WHEN** Raven has received reports from all seven tasks
- **THEN** Raven mails `admiral@localhost` a consolidated document with severity groups, cross-review references, shard-attributed Test Coverage findings, a Privacy section, and recommended next actions

#### Scenario: No findings produces a clean summary across five tracks
- **WHEN** all seven tasks report no findings of substance
- **THEN** Raven sends `admiral@localhost` a consolidated document summarizing the clean state across all five tracks and all three coverage shards

### Requirement: independent-review uses three fixed test-coverage shards

The test-coverage track SHALL admit exactly three Banshee tasks, one for each stable shard A, B, and C. Raven SHALL discover the repository's suites and files before dispatch and assign disjoint scopes covering every discovered test file.

#### Scenario: Coverage shards start sequentially and run concurrently after admission
- **WHEN** the `independent-review` template fires
- **THEN** Raven starts exactly three test-coverage Banshees with prefixes `REVIEW test-coverage-a`, `REVIEW test-coverage-b`, and `REVIEW test-coverage-c`, one per discovered shard, recording each confirmed task ID before starting the next
- **AND** previously admitted shard reviews can continue concurrently

#### Scenario: Raven waits for all three fixed coverage shards
- **WHEN** Raven collects reviewer reports
- **THEN** it waits for all three `review test-coverage-<shard> done <change?>` reports in addition to the docs, security, quality, and privacy reports before sending the consolidated findings

#### Scenario: Coverage findings retain shard attribution
- **WHEN** all three test-coverage reports arrive
- **THEN** the consolidated report contains one merged Test Coverage section with each finding attributed to shard A, B, or C

#### Scenario: Coverage shards adapt to the target repository
- **WHEN** Indy starts its test-coverage reviews for a repository with test suites in repository-specific locations
- **THEN** Raven discovers those suites and assigns three non-overlapping scopes that collectively cover the discovered test files
- **AND** the scopes do not depend on fixed directory names

#### Scenario: Repository has no discoverable tests
- **WHEN** Indy starts its test-coverage reviews and no test files or test-suite metadata can be found
- **THEN** the coverage reports state that no tests were discovered and do not assume conventional paths

#### Scenario: Discovery uses the target repository
- **WHEN** Raven builds the shards
- **THEN** it uses the target tree and project metadata, prefers independent suites, and splits files deterministically if there are fewer than three suites

#### Scenario: No test suite is discoverable
- **WHEN** discovery finds no tests
- **THEN** the reports say so without assuming paths or inventing tests

#### Scenario: Shard tasks are started and collected in order
- **WHEN** Raven dispatches the three shards
- **THEN** it starts them sequentially, records each confirmed task ID before the next start, and collects all three reports before consolidation

### Requirement: independent-review derives privacy scope from the target repository

The privacy review SHALL discover relevant maintained files and repository-specific identifiers from the target repository instead of limiting its search to fixed directory names or project-specific examples.

#### Scenario: Privacy review covers a repository with a different layout
- **WHEN** the target repository keeps source, documentation, specifications, configuration, or CI files outside conventional directory names
- **THEN** the privacy reviewer discovers and includes those relevant files in its scan
- **AND** it does not skip them because they are outside a hard-coded path list

### Requirement: Native Work Ledger review is a bounded pilot

An explicitly selected review pilot SHALL record worker checks, acceptance criteria and evidence in the native Work Ledger within a single Ghostship retained review task where supported. The ledger SHALL preserve the scope of that review and SHALL NOT schedule crew work or pass findings to independent reviewers. The standard independent-review workflow SHALL retain its existing behavior.

#### Scenario: Check has evidence

- **WHEN** a worker completes a pilot review item with the required evidence
- **THEN** the ledger shows the associated worker and the acceptance result

#### Scenario: Worker is interrupted or evidence is missing

- **WHEN** a check cannot complete its acceptance criteria
- **THEN** the review leaves the item unresolved and reports the gap

#### Scenario: Native path cannot preserve lifecycle

- **WHEN** the pilot loses task continuity, runs on an unsupported harness or requires a separate conductor session
- **THEN** the pilot records the limitation and the standard retained review remains available
