# Spec Delta

## ADDED Requirements

### Requirement: PR CI gates isolated service-level end-to-end flows
Pull-request CI SHALL run critical service-level end-to-end flows against an isolated local stack with disposable data. The suite SHALL NOT depend on the production fleet or provider-authenticated model dispatch, and any failure SHALL fail the PR job.

#### Scenario: Keyed dashboard authenticates through Portal
- **WHEN** the CI E2E suite uses a configured test API key to log in through Portal
- **THEN** it verifies a successful session and access to protected dashboard content

#### Scenario: Batch and bundle/diff flows run through the transport
- **WHEN** the CI E2E suite exercises batch dispatch and bundle/diff evacuation
- **THEN** it verifies the running transport's externally observable results using disposable test data

#### Scenario: Crew launch uses synthetic job-local credentials
- **WHEN** the job provisions its own Portal and Transport secrets and registers a synthetic static credential for the test backend
- **THEN** normal launch and dispatch succeed through the local ACP fixture without provider authentication or access to stored operator credentials

#### Scenario: Critical service-level flow fails
- **WHEN** any required service-level E2E assertion fails
- **THEN** the PR CI job fails and reports the failed flow

### Requirement: PR CI runs a real-browser Radar mailbox smoke test
Pull-request CI SHALL exercise Radar's authenticated mailbox history flow in a real browser, including loading, success, an unavailable response, and a successful retry, using the isolated test environment.

#### Scenario: Browser opens authenticated mailbox history
- **WHEN** the browser test signs in and opens a crew's Messages view
- **THEN** it verifies that mail subjects are rendered and no message body or attachment is shown

#### Scenario: Browser receives unavailable mailbox history
- **WHEN** the test transport reports mailbox history unavailable
- **THEN** the browser displays the unavailable state and exposes retry without presenting an empty-mailbox result

#### Scenario: Retry recovers mailbox history
- **WHEN** the operator selects retry after an unavailable response and the next read succeeds
- **THEN** the unavailable state clears and the view displays the expected mail subjects without bodies or attachments

## MODIFIED Requirements

### Requirement: e2e suite fixture model

Each existing live-fleet E2E module SHALL launch one module-level `SHARED_CREW_ID` crew in `setUpModule` and nuke it in `tearDownModule`. Stateless classes SHALL reuse it and SHALL NOT launch or nuke per class.

#### Scenario: Module-level crew is launched once per file
- **WHEN** the e2e test runner imports a test file
- **THEN** exactly one `setUpModule` launch call is made for that file, shared by all stateless test classes within it

#### Scenario: Module-level crew is torn down after all tests in the file complete
- **WHEN** all tests in a test file have run
- **THEN** `tearDownModule` nukes the shared crew exactly once

#### Scenario: Stateless test classes use the shared crew
- **WHEN** `TestDispatchPickup`, `TestSupplyEvac`, `TestScheduleTool`, `TestResponseSchemas`, or the stateless `TestErrorPaths` tests run
- **THEN** they operate against the module-level shared crew and do not launch or nuke any crew of their own

#### Scenario: TestSteerTool uses its own crew
- **WHEN** `TestSteerTool.setUpClass` runs
- **THEN** a dedicated crew named `e2e-steer` is launched; `tearDownClass` nukes it

#### Scenario: TestCrewLifecycle uses its own crew
- **WHEN** `TestCrewLifecycle.test_launch_and_nuke` runs
- **THEN** it launches and nukes a dedicated `e2e-lifecycle` crew independently of the shared crew

#### Scenario: TestCaptainStatusStoppedCrew uses its own crew
- **WHEN** `TestCaptainStatusStoppedCrew.setUpClass` runs
- **THEN** a dedicated crew is launched and stopped via Podman; `tearDownClass` nukes it

#### Scenario: TestErrorPaths lifecycle tests use throw-away crews
- **WHEN** `test_pickup_nonexistent_task`, `test_launch_duplicate_crew`, or `test_nuke_without_confirm` runs
- **THEN** each test launches and nukes its own short-lived throw-away crew within the test method body, using a distinct `crew_id` that does not collide with `SHARED_CREW_ID`

#### Scenario: Isolated PR suite owns its disposable fixture
- **WHEN** the separate isolated PR E2E suite runs
- **THEN** its fixtures own their stack and crew lifetimes independently of the live-fleet module fixture
- **AND** the per-module SHARED_CREW_ID rule does not constrain the isolated suite
