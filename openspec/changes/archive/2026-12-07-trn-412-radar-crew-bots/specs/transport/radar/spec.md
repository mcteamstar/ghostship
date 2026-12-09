# Spec Delta

## ADDED Requirements

### Requirement: Radar reads crew Bot enrollment

Radar SHALL expose a per-crew Bot roster through the existing authenticated proxy and SHALL read it without waking crews, repairing enrollment or refreshing gateway credentials.

#### Scenario: Crew gateway is unavailable

- **WHEN** an operator opens the roster for a stopped or unreachable crew
- **THEN** the roster returns available saved enrollment with live status unavailable

#### Scenario: No Portal session

- **WHEN** an unauthenticated client requests the roster on a keyed installation
- **THEN** Portal denies the request
