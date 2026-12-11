# testing/workflow Delta Spec (TRN-426)

## Changed Requirements

### Requirement: MCP transport layer is covered by CI

Pull-request CI SHALL run a filtered subset of the pytest e2e suite (MCP transport
layer) against the isolated disposable stack. Tests that require real AI backend
behaviour (steer, backend reauth) SHALL be explicitly excluded.

#### Scenario: MCP transport tests run in isolated CI
- **WHEN** the isolated-e2e CI job runs
- **THEN** `pytest tests/e2e` is invoked with `-k "not steer and not reauth"` after
  `test_service.py` completes
- **AND** test failures fail the CI job

#### Scenario: Steer and reauth tests are excluded
- **WHEN** the filtered pytest invocation runs
- **THEN** `TestSteerTool` and `TestBackendReauthCycle` are not collected or executed
