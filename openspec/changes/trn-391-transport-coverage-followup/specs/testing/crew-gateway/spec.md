# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: _crew_api_with_recovery test coverage`
- TO: `### Requirement: Crew gateway recovery behavior has direct test coverage`

## MODIFIED Requirements

### Requirement: Crew gateway recovery behavior has direct test coverage
Tests SHALL verify the current crew gateway client's observable recovery behavior, including safe read retries, explicit auth refresh, restoration, typed refusal, and uncertain write acceptance.

#### Scenario: Phase 0 — transient 503 is retried
- **WHEN** a read receives a transient gateway 503 and a retryable success follows
- **THEN** the client returns the successful response without starting an unnecessary restore

#### Scenario: Gateway already recovered
- **WHEN** a read fails to connect and a subsequent probe finds a healthy gateway
- **THEN** the client retries the read without restoring the crew

#### Scenario: Phase 2 — dead gateway triggers container restart
- **WHEN** the gateway stays unreachable following a read failure
- **THEN** recovery restores the crew before retrying or reports the failed restoration

#### Scenario: Gateway returns an explicit refusal
- **WHEN** the gateway returns a recognized session or recovery response
- **THEN** tests verify its refusal classification independently of the request recovery path
- **AND** request recovery follows the documented method-specific handling, including unknown write acceptance when the outcome is uncertain

#### Scenario: Write acceptance is uncertain
- **WHEN** an interrupted write cannot be determined to have succeeded or failed
- **THEN** recovery reports unknown acceptance without replaying the write

#### Scenario: Phase 1 — stale cookie triggers refresh
- **WHEN** the gateway explicitly rejects an operation because a refreshable credential is stale
- **THEN** recovery refreshes the credential before the one permitted retry

#### Scenario: _ensure_crew_running leader failure propagates to waiters
- **WHEN** the leader coroutine in `_ensure_crew_running` raises during restart
- **THEN** waiters receive the same exception rather than proceeding with stale registry status
