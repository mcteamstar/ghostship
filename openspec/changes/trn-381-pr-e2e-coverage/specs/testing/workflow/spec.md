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

#### Scenario: Critical service-level flow fails
- **WHEN** any required service-level E2E assertion fails
- **THEN** the PR CI job fails and reports the failed flow

### Requirement: PR CI runs a real-browser Radar mailbox smoke test
Pull-request CI SHALL exercise Radar's authenticated mailbox history flow in a real browser, including loading, success, and unavailable states, using the isolated test environment.

#### Scenario: Browser opens authenticated mailbox history
- **WHEN** the browser test signs in and opens a crew's Messages view
- **THEN** it verifies that the mailbox history is rendered and the message body remains unavailable

#### Scenario: Browser receives unavailable mailbox history
- **WHEN** the test transport reports mailbox history unavailable
- **THEN** the browser displays the unavailable state and exposes retry without presenting an empty-mailbox result
