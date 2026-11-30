# Spec Delta

## MODIFIED Requirements

### Requirement: independent-review uses three fixed test-coverage shards

The test-coverage track SHALL admit exactly three Banshee tasks, one for each stable shard A, B, and C. Before dispatch, Raven SHALL discover the target repository's test suites and test files from its contents and project metadata, then assign mutually exclusive scopes whose union covers all discovered test files. Raven SHALL prefer independent suites and SHALL split files deterministically when fewer than three independent suites exist. Shard scopes SHALL NOT assume directory names from another repository. If no tests are discoverable, the coverage reports SHALL state that instead of inventing paths or tests. Raven SHALL start the shard tasks sequentially, record each confirmed task ID before starting the next, and collect all three reports before consolidation.

#### Scenario: Three fixed test-coverage shards dispatch in parallel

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

#### Scenario: Raven waits for all three coverage shards

- **WHEN** Raven collects reviewer reports
- **THEN** it waits for all three `review test-coverage-<shard> done <change?>` reports in addition to the docs, security, quality, and privacy reports before sending the consolidated findings

#### Scenario: Coverage findings retain shard attribution

- **WHEN** all three test-coverage reports arrive
- **THEN** the consolidated report contains one merged Test Coverage section with each finding attributed to shard A, B, or C

## ADDED Requirements

### Requirement: independent-review derives privacy scope from the target repository

The privacy review SHALL discover relevant maintained files and repository-specific identifiers from the target repository instead of limiting its search to fixed directory names or project-specific examples.

#### Scenario: Privacy review covers a repository with a different layout

- **WHEN** the target repository keeps source, documentation, specifications, configuration, or CI files outside conventional directory names
- **THEN** the privacy reviewer discovers and includes those relevant files in its scan
- **AND** it does not skip them because they are outside a hard-coded path list
