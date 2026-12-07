## MODIFIED Requirements

### Requirement: Dispatch accepts one task or a bounded batch

The `dispatch` tool SHALL accept either `task` for one task or a mutually exclusive `tasks` list within the configured batch limits. The batch shares the crew, agent, model and resolved slot. Partial acceptance and the batch response and registry contract apply to all batch submissions.

#### Scenario: Batch dispatch — task and tasks both supplied

- **WHEN** `dispatch` is called with both `task` and `tasks` supplied
- **THEN** the system returns `{"error": "Provide either task or tasks, not both"}`

#### Scenario: Batch dispatch — tasks list too small

- **WHEN** `dispatch` is called with `tasks` containing exactly one item
- **THEN** the system returns `{"error": "tasks must contain at least 2 items; use task= for a single dispatch"}`

#### Scenario: Batch dispatch — tasks list too large

- **WHEN** `dispatch` is called with `tasks` containing more than `GA_BATCH_MAX_TASKS` items
- **THEN** the system returns `{"error": "tasks exceeds maximum batch size of <GA_BATCH_MAX_TASKS>"}`

#### Scenario: Batch dispatch — invalid agent

- **WHEN** `dispatch` is called with `tasks=[...]` and an agent name outside the six-persona roster
- **THEN** the system returns a validation error without dispatching any task

#### Scenario: Batch dispatch uses same validation as single dispatch

- **WHEN** `dispatch` is called with `tasks=[...]` and an agent not on the six-persona roster
- **THEN** the system returns a validation error without dispatching any task

#### Scenario: Batch dispatch records last_task_at per task

- **WHEN** `dispatch` is called with `tasks=[...]` and all `/api/spawn` calls succeed
- **THEN** the transport updates `last_task_at` in the crew registry for each successfully dispatched task

#### Scenario: Enrolled batch uses one member slot by default
- **WHEN** `dispatch` is called with `tasks=[...]` and no `slot` for an enrolled persona
- **THEN** every `/api/spawn` request uses the same `parent_session=<verified thread key>` and the response identifies that member slot

#### Scenario: Unenrolled batch is headless by default
- **WHEN** `dispatch` is called with `tasks=[...]` and no `slot` for a permitted persona outside the deployed member roster
- **THEN** no `/api/spawn` request has a `parent_session` and the response has `slot: null`

#### Scenario: False forces every batch task headless
- **WHEN** `dispatch` is called with `tasks=[...]` and `slot=False` for an enrolled persona
- **THEN** no `/api/spawn` request has a `parent_session` and the response has `slot: null`

#### Scenario: Legacy True shares the default member slot
- **WHEN** `dispatch` is called with `tasks=[...]` and `slot=True` for an enrolled persona
- **THEN** the resolver logs a warning, every task uses the same member slot as `slot=None`, and no per-task slots are created

#### Scenario: Named batch slots are rejected
- **WHEN** `dispatch` is called with `tasks=[...]` and `slot="my-batch"`
- **THEN** the boolean-or-null tool input contract rejects the request and no named session is created

### Requirement: Dispatch routes member slots by enrollment

The system SHALL dispatch a task to a named persona in a specified crew as a dedicated retained run and return a task ID. `slot=None` routes enrolled personas to their pre-created member DM slot and leaves roles outside the deployed member roster headless. `slot=False` forces headless dispatch.

Legacy `True` SHALL emit a warning and use the default enrollment-based resolution. It SHALL never create a legacy session.

#### Scenario: Dispatch to an existing crew
- **WHEN** dispatch is called with a task, an agent, and an existing `crew_id`
- **THEN** the system ensures the crew is running, sends a dedicated-run request to `/api/spawn`, and returns a task ID, dispatched status, creation timestamp, and resolved slot

#### Scenario: Dispatch without crew_id when crews exist
- **WHEN** dispatch is called without `crew_id` and one or more crews are registered
- **THEN** the system returns an error listing live crew IDs instead of guessing

#### Scenario: Dispatch when no crews exist
- **WHEN** dispatch is called without `crew_id` and no crews are registered
- **THEN** the system returns an error instructing the caller to launch a crew first

#### Scenario: Enrolled persona uses its member slot by default
- **WHEN** dispatch is called without `slot` for an enrolled persona
- **THEN** `/api/spawn` uses `parent_session=<verified thread key>` and the response identifies that member slot

#### Scenario: Unenrolled persona is headless by default
- **WHEN** dispatch is called without `slot` for a permitted persona outside the deployed member roster
- **THEN** `/api/spawn` has no `parent_session` and the response has `slot: null`

#### Scenario: Explicit false forces headless dispatch
- **WHEN** dispatch is called with `slot=False` for an enrolled persona
- **THEN** `/api/spawn` has no `parent_session` and the response has `slot: null`

#### Scenario: Dashboard allocation does not choose a bridge slot
- **WHEN** a crew has a dashboard port and an enrolled persona is dispatched without a `slot` argument
- **THEN** the task uses the persona's verified member DM slot

#### Scenario: No dashboard port does not change enrollment-based routing
- **WHEN** a crew has no dashboard port and an enrolled persona is dispatched without a `slot` argument
- **THEN** the task uses its pre-created member DM slot

#### Scenario: True does not create a per-task slot
- **WHEN** dispatch is called with `slot=True`
- **THEN** the resolver logs a warning, applies the `slot=None` enrollment-based routing, and creates no per-task slot

#### Scenario: String-valued slots are invalid tool inputs
- **WHEN** an MCP dispatch request supplies a string value for `slot`
- **THEN** the boolean-or-null tool input contract rejects the request and no named session is created

#### Scenario: slot=True logs a warning and resolves as None
- **WHEN** `dispatch()` is called with `slot=True`
- **THEN** the transport logs a WARNING indicating `slot=True` is not a valid value
- **THEN** the dispatch proceeds as if `slot=None` was passed

#### Scenario: Deployed persona has an unverified binding
- **WHEN** a single or batch dispatch uses default slot selection for a deployed role whose binding cannot be verified
- **THEN** dispatch returns a retryable enrollment error before spawning any task

#### Scenario: Member route changes before spawn

- **WHEN** single dispatch, batch dispatch, or Captain has resolved a member route and the gateway context changes before a task is admitted
- **THEN** each subsequent spawn uses the binding verified for the current context or defers with a retryable enrollment error
- **AND** any already accepted task IDs remain valid
