# Spec Delta

## ADDED Requirements

### Requirement: Radar opens verified Bot threads

The crew inspector SHALL show verified roles including unused Bots and offer a thread link when the crew has an active allocated dashboard and verified slug.

#### Scenario: Unused Banshee is verified

- **WHEN** an operator opens the Bots view of a running crew with a dashboard
- **THEN** Banshee is visible and opens its standing thread

#### Scenario: Crew state changes before navigation

- **WHEN** the operator clicks a Bot link after its crew has stopped or its dashboard route has been removed or reassigned
- **THEN** an existing route for the expected crew uses the normal Portal wake path
- **AND** a removed or reassigned route never opens another crew through the stale link

#### Scenario: Thread link is unavailable

- **WHEN** a crew is sleeping, has no dashboard or a role has no verified slug
- **THEN** Radar shows the reason and leaves the crew dashboard and other inspector actions intact
