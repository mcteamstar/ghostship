# Spec Delta

## MODIFIED Requirements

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
