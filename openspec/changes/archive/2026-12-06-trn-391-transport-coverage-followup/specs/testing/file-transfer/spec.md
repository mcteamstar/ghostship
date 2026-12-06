# Spec Delta

## ADDED Requirements

### Requirement: Isolated E2E covers supplied content used by a task
The PR service E2E harness SHALL verify content supplied to a real disposable crew workspace is available to a task dispatched to that crew.

#### Scenario: Dispatched task consumes a supplied file
- **WHEN** a test supplies a file with known contents and dispatches a deterministic task to read it
- **THEN** pickup returns a result derived from that file and matches the expected content
