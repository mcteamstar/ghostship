# Spec Delta

## ADDED Requirements

### Requirement: Isolated E2E covers Captain order and stop
The PR service E2E harness SHALL exercise Captain order and stop against a disposable crew using the deterministic provider fixture.

#### Scenario: Ordered Captain can be stopped
- **WHEN** the test orders a Captain for the disposable crew and then stops it
- **THEN** Captain status shows activation followed by paused scheduling
