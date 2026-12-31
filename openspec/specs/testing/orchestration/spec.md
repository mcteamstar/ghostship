# test-orchestration Specification

## Purpose

Gives the project one discoverable home and one entry point for every test suite — unit, integration, and E2E — so "run the tests" is a single command instead of knowing where each suite lives and how to invoke it.

## Requirements

### Requirement: Single test root
All test suites SHALL live under the repository-root `tests/` directory. No test files SHALL live outside `tests/` in application source directories (e.g. `transport/`) once this change completes.

#### Scenario: Python unit tests relocated
- **WHEN** a contributor looks for the transport server's test suite
- **THEN** they find it under `tests/` (not `transport/`), organized by the layout chosen in this change's `design.md`

#### Scenario: New test added
- **WHEN** a contributor adds a new test for any part of the system
- **THEN** the correct location is unambiguous from the existing `tests/` layout — no new top-level test location is needed

### Requirement: Suite categories
Tests SHALL be organized into at least three categories: unit (no external dependencies — Podman, network, a live install — required), integration (requires a real Podman socket/runtime but not a full ghostship install), and E2E (requires an actual running `ga-transport` and exercises real MCP-tool-level flows like `launch` → `dispatch` → `pickup`). Each category SHALL be independently selectable when running the orchestrator.

#### Scenario: Unit suite runs without Podman
- **WHEN** the unit suite is run in an environment with no Podman binary or socket
- **THEN** all unit tests execute and pass (Podman-dependent test classes/methods remain self-skipping via their existing `skipUnless` guards, as they do today)

#### Scenario: Unit suite runs without bash subprocess support
- **WHEN** the unit suite is run in a container environment where bash subprocesses hang
- **THEN** all unit tests execute and complete without hanging, because no test in the suite spawns an unbounded bash subprocess

#### Scenario: E2E suite is a first-class, if initially small, category
- **WHEN** the orchestrator is asked to run the E2E suite
- **THEN** it runs whatever E2E tests exist under that category (even zero or one today) without special-casing — adding a new E2E test requires no orchestrator changes

### Requirement: Unit suite runs without marker exclusion
The unit test suite SHALL run to completion under `pytest tests/unit/` with no `-m` marker filter required. No test SHALL depend on a workaround marker (such as `slow`) to prevent hangs or import failures.

#### Scenario: No marker exclusion in CI unit test invocation
- **WHEN** the CI script runs the unit suite
- **THEN** the pytest invocation does NOT pass `-m "not slow"` or any equivalent marker exclusion flag

#### Scenario: pytest.ini declares no workaround markers
- **WHEN** `pytest.ini` is inspected
- **THEN** no `slow` marker (or any marker whose sole purpose was to exclude hanging tests) is declared in the `markers` section

#### Scenario: Full unit suite completes without hangs
- **WHEN** `pytest tests/unit/` is run with no filter flags
- **THEN** pytest exits within a reasonable time (no indefinite hang) and reports a final pass/fail result

### Requirement: Test suite dependencies are complete
All Python packages imported by any test file in `tests/unit/` SHALL be available in the test environment without requiring manual installation steps outside the declared test dependencies.

#### Scenario: starlette importable in test environment
- **WHEN** `pytest tests/unit/test_server.py tests/unit/test_radar_server.py` is run after installing declared test dependencies
- **THEN** no `ModuleNotFoundError` is raised for `starlette` or any of its transitive imports

#### Scenario: httpx importable in test environment
- **WHEN** `pytest tests/unit/` is run after installing declared test dependencies
- **THEN** no `ModuleNotFoundError` is raised for `httpx`

#### Scenario: test_server.py and test_radar_server.py pass with no missing-module errors
- **WHEN** the test venv is built from the declared test dependency list
- **THEN** `test_server.py` and `test_radar_server.py` collect and execute without any `ModuleNotFoundError` at import time

### Requirement: Single orchestrator entry point

A single script, `scripts/run.sh`, SHALL run any combination of the unit, integration, and E2E categories, selected with `--unit`, `--integration`, `--e2e`, or `--all`. With no flags it runs all three. It SHALL produce one aggregate pass/fail summary across the categories it runs and exit non-zero if any category fails. The E2E category SHALL run `pytest tests/e2e --ignore=tests/e2e/isolated -p no:xdist` in one process.

#### Scenario: Run everything
- **WHEN** `scripts/run.sh` is invoked with no flags (or with `--all`)
- **THEN** unit, integration, and E2E suites all run, and the aggregate summary lists a PASS or FAIL result for each

#### Scenario: Run a single category
- **WHEN** `scripts/run.sh --unit` is invoked
- **THEN** only unit tests run; integration and E2E suites are not invoked

#### Scenario: Any suite failure fails the run
- **WHEN** any invoked suite reports one or more failures
- **THEN** the orchestrator's own exit code is non-zero, regardless of how many other suites passed

#### Scenario: E2E category runs serially under pytest
- **WHEN** the E2E category is selected
- **THEN** the orchestrator runs `pytest tests/e2e --ignore=tests/e2e/isolated -p no:xdist` as one process and reports its result in the aggregate summary

### Requirement: CI runs the orchestrator

`.github/workflows/test.yml` SHALL run the unit and integration categories through `scripts/run.sh`, and SHALL run the isolated E2E lane through `tests/e2e/isolated/run.sh`, which builds its own disposable stack.

#### Scenario: CI invocation
- **WHEN** the `tests` GitHub Actions workflow runs
- **THEN** it calls `scripts/run.sh --unit` and `scripts/run.sh --integration`, and runs `tests/e2e/isolated/run.sh` for the isolated E2E lane

### Requirement: E2E test classes minimize crew launch overhead
E2E test classes that perform no cross-test mutation of shared crew state SHALL use `setUpClass`/`tearDownClass` to launch exactly one crew container for the lifetime of the class, rather than launching and nuking a container before and after every individual test method.

#### Scenario: Class-level crew for stateless test classes
- **WHEN** an e2e test class contains multiple test methods that all operate on the same crew without mutating shared state between them
- **THEN** the crew is launched once in `setUpClass` and nuked once in `tearDownClass`; no per-test setUp/tearDown launches occur

#### Scenario: TestCrewLifecycle remains per-test
- **WHEN** the `TestCrewLifecycle` class runs
- **THEN** each test method that exercises the full launch→verify→nuke→verify lifecycle gets its own fresh crew via per-test `setUp`/`tearDown`, unchanged from the current behaviour

#### Scenario: TestErrorPaths uses shared crew for stateless errors
- **WHEN** `TestErrorPaths` runs its stateless error-path tests (tests that call a non-existent crew or a non-existent task on the shared crew)
- **THEN** those tests operate against a single shared class-level crew that is launched in `setUpClass` and nuked in `tearDownClass`

#### Scenario: TestErrorPaths per-test throw-away crews for lifecycle-touching tests
- **WHEN** `test_pickup_nonexistent_task`, `test_launch_duplicate_crew`, or `test_nuke_without_confirm` run within `TestErrorPaths`
- **THEN** each of those three tests launches its own short-lived crew with a distinct name and nukes it within the test method body, independent of the shared class-level crew

### Requirement: TestResponseSchemas reuses setUpClass launch result
The `TestResponseSchemas.test_launch_response_shape` test SHALL NOT launch a second independent crew to validate the launch response shape. Instead, it SHALL reuse the crew already launched in `setUpClass` (stored on `cls`) to assert the expected fields, or launch a distinct named crew only when a truly fresh launch is needed for field verification purposes.

#### Scenario: No redundant launch in test_launch_response_shape
- **WHEN** `TestResponseSchemas.test_launch_response_shape` runs
- **THEN** it verifies launch response fields on a crew that is already running (from `setUpClass`) rather than launching an additional crew purely for schema verification
