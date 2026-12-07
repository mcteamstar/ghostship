## ADDED Requirements

### Requirement: Pickup polling applies one end-to-end deadline

Positive-timeout pickup SHALL count initial reads and downstream calls against one monotonic deadline and return available results on expiration. Zero-timeout pickup SHALL retain its single snapshot behavior.

#### Scenario: Mailbox or gateway exhausts the budget
- **WHEN** A positive-timeout pickup starts and downstream I/O consumes its budget
- **THEN** Pickup returns within the bounded budget with any available results and the appropriate timeout reason

#### Scenario: Concurrent reads require gateway recovery
- **WHEN** Two failing reads for the same crew overlap during pickup
- **THEN** The reads share one recovery and enrollment attempt while each retains its own deadline
