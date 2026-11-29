# Spec Delta

## ADDED Requirements

### Requirement: Mailbox history timeout covers the proxy request window
Radar SHALL allow mailbox history requests to complete for at least the configured upstream proxy timeout plus response handling time. If the proxy times out, Radar SHALL show an unavailable or timeout state and SHALL NOT present the result as an empty mailbox.

#### Scenario: Mailbox response arrives after the general browser timeout
- **WHEN** mailbox history responds after the browser's general request timeout but within the configured mailbox request budget
- **THEN** the browser keeps the request active and renders the returned history

#### Scenario: Mailbox proxy request times out
- **WHEN** the proxy returns its timeout or unreachable response
- **THEN** Radar shows mailbox history as unavailable with its retry action available

### Requirement: Copy feedback follows the latest operation
The crew ID copy control SHALL display feedback for the latest user-initiated copy operation. A prior asynchronous result or timer SHALL NOT replace or clear feedback for a newer operation.

#### Scenario: Copy operations resolve out of order
- **WHEN** a newer copy operation completes before an earlier operation
- **THEN** the earlier result does not replace the newer operation's feedback

#### Scenario: An older feedback timer expires
- **WHEN** a later copy operation is still showing feedback as an earlier operation's timer expires
- **THEN** the earlier timer does not clear the later feedback
