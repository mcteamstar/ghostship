# Spec Delta

## ADDED Requirements

### Requirement: Stopped-crew mailbox archive reads are bounded
When the transport reads mailbox metadata from a stopped crew, it SHALL enforce a fixed 64 MiB per-mailbox archive limit while consuming the stream and SHALL NOT buffer an unbounded archive in memory. If the limit is exceeded, the mailbox read SHALL fail as unavailable and release the streamed response.

#### Scenario: Stopped mailbox archive exceeds its byte limit
- **WHEN** a stopped crew's mailbox archive exceeds 64 MiB
- **THEN** the transport stops consuming the archive, closes the response, and reports mailbox history as unavailable without returning partial data

#### Scenario: Stopped mailbox archive fits within its byte limit
- **WHEN** a stopped crew's mailbox archive is at or below 64 MiB
- **THEN** the transport returns the bounded mailbox metadata using the existing history response contract
