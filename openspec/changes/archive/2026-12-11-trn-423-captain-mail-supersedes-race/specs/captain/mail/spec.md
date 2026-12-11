# captain/mail Delta Spec (TRN-423)

## Changed Requirements

### Requirement: Supersedes chain is fork-free under concurrent orders

The captain mail delivery function SHALL ensure that concurrent calls cannot produce
a forked Supersedes chain (two messages both claiming to supersede the same prior
message ID).

#### Scenario: Concurrent orders produce a linear chain
- **GIVEN** two concurrent captain order deliveries to the same crew
- **WHEN** both complete successfully
- **THEN** the resulting Supersedes chain is linear — each message supersedes the
  one before it, with no forks

### Requirement: Failed delivery leaves no phantom Message-ID

If mail delivery fails, the registry SHALL NOT record a `last_captain_message_id`
that no delivered message carries.

#### Scenario: Delivery failure leaves chain intact
- **GIVEN** a captain order whose `container_exec_checked` delivery raises
- **WHEN** the exception propagates
- **THEN** `last_captain_message_id` is unchanged from its value before the call
