# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: Radar is read-only in this change`
- TO: `### Requirement: Radar limits fleet controls`

## MODIFIED Requirements

### Requirement: Per-crew detail fetched from Radar's per-crew endpoints

Radar SHALL use its same-origin per-crew endpoints through Portal. The inspector SHALL read Captain state from the fleet payload and SHALL NOT request scheduled jobs or the crew crons endpoint.

#### Scenario: Expanding a crew row shows agent and captain state
- **WHEN** the operator expands a crew row in the Radar UI
- **THEN** the SPA renders a running crew's active tasks from `GET /api/crews/{crew_id}/agents`, or a stopped crew's active tasks from the fleet payload agents array
- **THEN** captain state (enabled/paused, schedule, current task) is rendered from the `captain` field in the fleet payload
- **THEN** no request is sent to `/crews/{crew_id}/api/crons` and no scheduled jobs are appended

#### Scenario: Stopped crew detail shows appropriate message
- **WHEN** the operator expands a stopped crew row
- **THEN** task and captain state from the registry are shown (no gateway probe)
- **THEN** a message indicates live schedule data is unavailable

#### Scenario: Running detail uses live agents
- **WHEN** the inspector opens for a running crew
- **THEN** its active tasks come from GET /api/crews/{crew_id}/agents

#### Scenario: Stopped detail uses registry data
- **WHEN** the inspector opens for a stopped crew
- **THEN** it shows task and Captain state from the fleet payload, explains that live schedule data is unavailable, and makes no live crew request

### Requirement: Radar limits fleet controls

Radar SHALL omit controls for launching, nuking, dispatching, and steering crews. Credential refresh SHALL follow the Radar UI spec.

#### Scenario: No write actions available
- **WHEN** an operator opens Radar and selects a crew
- **THEN** the UI offers no controls for launch, nuke, dispatch, or steer
- **AND** an eligible crew can still offer Refresh auth through the documented same-origin POST
