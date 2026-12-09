# crew-member-enrollment Specification

## Purpose
Binds deployed agents to named KiroCrew member threads at launch and restart, recording enrollment so dispatch can use each agent’s attested member session.

## Requirements

### Requirement: Agent enrollment at crew launch

Ghostship SHALL reconcile deployed Academy roles with their existing named KiroCrew Bots after gateway readiness. It SHALL record a role as enrolled only when the gateway confirms its member and standing-thread binding. Reconciliation SHALL be idempotent and failures SHALL be observable and retryable per role.

#### Scenario: Agents are enrolled at fresh crew launch

- **WHEN** a crew launches and its gateway becomes ready
- **THEN** Ghostship opens or recovers each deployed role's standing thread and records the role, member, and returned slot key after verification
- **AND** the registry's `enrolled_agents` list contains only verified roles

#### Scenario: Enrollment survives crew restart

- **WHEN** a stopped crew or its gateway restarts with the same role and memory configuration
- **THEN** reconciliation reuses the existing Bot and standing history and refreshes the binding before member routing resumes

#### Scenario: Enrollment is idempotent and non-fatal

- **WHEN** enrollment is repeated for an existing role or another role fails verification
- **THEN** the existing Bot and history remain intact and the failure is reported without blocking healthy roles

#### Scenario: Legacy registry is reconciled before routing

- **WHEN** an existing crew has only enrollment names recorded
- **THEN** Ghostship verifies its member bindings before using them for routing

#### Scenario: Conflicting bindings are rejected

- **WHEN** the gateway reports a different member for the requested role or two roles resolve to the same slot
- **THEN** Ghostship declines the conflicting binding and reports the affected role

#### Scenario: Gateway authentication changes during reconciliation

- **WHEN** enrollment resolves a standing thread while the crew's gateway authentication context changes
- **THEN** the superseded result cannot be published or used to route a task
- **AND** Ghostship uses a binding verified for the current context or defers with a retryable reason

### Requirement: Agent memory store defaults at enrollment

Deployed roles SHALL use the default memory store unless an explicit pilot configuration selects a compatible private store. KiroCrew SHALL own vector retrieval defaults.

#### Scenario: memory_store "default" accepted under KiroCrew 0.9.0

- **WHEN** a crew launches without a private-memory pilot
- **THEN** its roles enroll with the default memory store and gateway-managed retrieval settings

#### Scenario: No extra memory config key required at enrollment

- **WHEN** a crew enrolls a role with the default memory store
- **THEN** Ghostship supplies no embedding model, ranking mode, or re-embedding override

#### Scenario: Pilot uses its gateway-selected thread

- **WHEN** an opted-in pilot opens its thread under a supported private store
- **THEN** Ghostship records the returned binding and uses it for enrolled dispatch
- **AND** the original store and thread history are retained for rollback

### Requirement: Member-based dispatch for enrolled agents

Dispatch SHALL use the gateway-verified standing thread for enrolled roles and echo the clean name. Roles outside the deployed member roster and explicit `slot=False` SHALL dispatch headless with no parent session and a null slot. Legacy `slot=True` SHALL follow the default route with a warning, and named slots SHALL be rejected.

#### Scenario: Enrolled agent dispatch uses member slot

- **WHEN** Ghost is dispatched with default slot selection
- **THEN** the spawned task uses the verified Ghost thread key as its parent session and the returned slot is `ghost`

#### Scenario: Unenrolled agent falls back to bridge/headless

- **WHEN** a permitted agent outside the deployed member roster is dispatched with default slot selection
- **THEN** the task is dispatched headless with a null slot

#### Scenario: Explicit headless overrides member slot

- **WHEN** a permitted agent is dispatched with `slot=False`
- **THEN** the task is dispatched headless with a null slot

#### Scenario: Only supported slot values are accepted

- **WHEN** dispatch receives a named slot
- **THEN** dispatch rejects the slot input

#### Scenario: Captain requires the verified Raven binding

- **WHEN** Captain is ready to start a retained run
- **THEN** it uses Raven's verified thread key as the parent session or defers the spawn with a retryable reason

### Requirement: Native Banshee enrollment is opt-in and verified

A disposable reviewer pilot SHALL compare native Banshee with the Academy baseline on the same seeded review and SHALL preserve the default enrollment path for other crews.

#### Scenario: Pilot enrollment repeats

- **WHEN** the enrolled pilot is reconciled or restarted
- **THEN** the same Bot ID and history remain accessible and the verified thread key routes retained tasks

#### Scenario: Native identifiers differ from the Academy role

- **WHEN** the pilot Bot ID, gateway member name or slug differs from the Academy role
- **THEN** the pilot verifies the identity and thread in the same crew and gateway context before routing by Academy role
- **AND** an uncorroborated or colliding binding defers pilot dispatch

#### Scenario: Pilot execution paths match the role

- **WHEN** the pilot runs a dashboard turn, retained task and child worker on the seeded review
- **THEN** each uses the expected backend and credential profile, workspace access and role capabilities for that execution path

#### Scenario: Native provisioning lacks parity

- **WHEN** a required ability, approval, workspace or backend behavior cannot be matched
- **THEN** the pilot records the gap and normal Academy routing remains available

#### Scenario: Pilot rolls back

- **WHEN** the original config and saved thread binding are restored
- **THEN** the original thread and its history reopen
