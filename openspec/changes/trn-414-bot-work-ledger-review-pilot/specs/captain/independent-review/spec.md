# Spec Delta

## ADDED Requirements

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
