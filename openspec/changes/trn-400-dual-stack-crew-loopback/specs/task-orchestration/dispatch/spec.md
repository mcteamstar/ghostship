## ADDED Requirements

### Requirement: Crew-local gateway sessions use a consistent loopback address

Ghostship SHALL choose a reachable loopback literal from `127.0.0.1` and `::1`, preferring IPv4 for a new session when both work. It SHALL bind the internal session cookie to the selected address and publish the cookie and address as one consistent pair. The spawn helper SHALL use that exact address for its gateway URL and default origin when no gateway origin is configured. The existing loopback destination restrictions, redirect rejection, and gateway IP binding SHALL remain in effect.

#### Scenario: Dual-stack clients select different localhost addresses
- **GIVEN** both loopback families are available and curl and Python would otherwise select different addresses
- **WHEN** Ghostship provisions the internal gateway session
- **THEN** minting and the spawn helper both use `127.0.0.1` and the task list succeeds

#### Scenario: Gateway listens on only one loopback family
- **WHEN** the gateway is reachable on only IPv4 or only IPv6
- **THEN** Ghostship provisions the session on that family and the helper uses it for every request

#### Scenario: Existing crew lacks an address or the family changes
- **WHEN** a pre-upgrade crew with cookie-only state is prepared for dispatch, or its selected family is no longer reachable
- **THEN** Ghostship establishes and verifies a fresh session on a reachable address and publishes the new pair before permitting crew-local dispatch
- **AND** it preserves the crew's workspace and credentials

#### Scenario: A running crew has healthy transport access but stale internal state
- **GIVEN** a retained crew has a healthy gateway, an old helper, and a cookie minted over IPv6 while the helper uses IPv4
- **WHEN** Captain prepares either a new check-in or a continuation
- **THEN** Ghostship upgrades the managed helper and validates and publishes a matching versioned session before dispatch
- **AND** the helper can list tasks and dispatch a reviewer

#### Scenario: New session publication fails
- **WHEN** a validated pair cannot be published to the crew or recorded in the registry
- **THEN** Captain holds dispatch and continuation with a diagnostic that omits secret values
- **AND** the next preflight reconciles the published state before proceeding, without restoring a cached older cookie

#### Scenario: No valid loopback session is available
- **WHEN** neither literal can establish a valid session or the published address is invalid
- **THEN** crew-local dispatch is held with a diagnostic that omits secret values
- **AND** no request is sent to a non-loopback destination or replayed across addresses
