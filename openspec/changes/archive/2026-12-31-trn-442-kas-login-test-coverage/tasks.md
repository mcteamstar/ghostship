# Tasks

## 1. Harness

- [x] 1.1 Add `test_kiro_profile_login.py` to `_OFFLINE_INTEGRATION_FILES` in `tests/conftest.py` once the test is hermetic (L7).
  Result: added. The file passes with the offline guard active.
- [x] 1.2 Replace the module-level environment reads in `tests/e2e/isolated/test_service.py` (lines 27 to 30) with a skip that names the missing variable. Verify that `pytest tests/` reports skips and no collection error (M4).
  Result: with the variables unset, the module skips and names `GHOSTSHIP_E2E_URL, GHOSTSHIP_E2E_API_KEY`. The whole `tests/` tree collects 2533 tests with no collection error.

## 2. Unit tests

- [x] 2.1 Test the `kas_api_key_first` override in generated crew config: true for an api-key Kiro crew, false for a sign-in Kiro crew, and unset for non-Kiro backends (H2; `transport/lifecycle.py` line 1275, callers in `transport/launcher.py` lines 793 and 1049).
  Result: the config tests are in `tests/unit/test_lifecycle.py`. The `finish_setup` caller (launcher.py line 1049) is covered by `test_kiro_setup_installs_the_vault_or_sets_the_key_precedence`. The wake path (launcher.py line 793) is covered by `TestWakeReappliesKasPrecedence` in `tests/unit/test_lifecycle.py`.
- [x] 2.2 Test `_propagate_credential`: a completed Kiro sign-in pushes the vault to running Kiro crews of the same profile, and skips stopped crews and other profiles (H3; `transport/login.py` lines 619 and 1349).
- [x] 2.3 Test the 409 guards in the Kiro login POST handler: 409 when a Kiro credential is already stored, and 409 when a flow is already pending (M5; `transport/login.py` `_handle_login_post`, lines 1199 to 1221).
- [x] 2.4 Test the 400 for a missing start URL or region on the identity-center start. The region rule is decided (KAS login rulings, decision 2: region stays required), so assert the 400 as the rule (M5; `transport/login.py` lines 1827 to 1830).
- [x] 2.5 Test the startup sweep: orphaned `ga-login-*` containers for Kiro, Claude and Codex are removed on startup (M8; `transport/lifecycle.py` lines 1032 to 1047).
  Result: the sweep is in `_reconcile_registry` (lifecycle.py line 1017), and the test covers it there.
- [x] 2.6 Test that the launch config writes `subagent_timeout_secs` from `GA_SUBAGENT_TIMEOUT_SECS` (L4; `transport/lifecycle.py` line 1226). The retired-key absence test already exists at `tests/unit/test_lifecycle.py` line 1542 and stays as it is.

## 3. Integration tests

- [x] 3.1 Add the fake KAS gateway fixture under `tests/` with scripted poll states: pending, choose_profile, authorized, expired, error (M6).
  Result: `FakeKasGateway` in `tests/fakes.py`.
- [x] 3.2 Add route tests with the fixture: builder-id and identity-center starts, each poll state, profile choice, and abort (M6; `tests/integration/test_kiro_profile_login.py`).
  Result: the starts stub `lifecycle._initiate_login`, as the existing test does. The poll, profile choice and cancel go through the real gateway client.
- [x] 3.3 Add launch-path tests in `tests/integration/test_profile_launch_flow.py`: a stored vault bundle is installed at setup, and an api-key credential sets the precedence flag (M7).
  Result: the test passes the stored payload as `auth_b64`, as `transport/tools.py` does. It runs through `finish_setup`, not the wake path.
- [x] 3.4 Add a readiness guard case: a mock status response with `usable` false blocks dispatch with `not_authenticated`, and `usable` true lets dispatch through (L6; `transport/kiro_signin.py`).
  Result: `TestDispatchFromSignInStatus` in `tests/unit/test_kiro_signin.py`.

## 4. Verify

- [x] 4.1 Run the unit and integration suites and record the counts in the change notes.
- [x] 4.2 Run `scripts/security_scan.py` and confirm it passes.

## Notes

- Unit suite: 2433 passed, 4 skipped (`./.venv/bin/python -m pytest tests/unit -q`), counted with the wake-path tests.
- Touched suites, including the two integration files: 183 passed.
- Collection of the whole `tests/` tree: 2533 tests, no collection error.
- Security scan: pass.
- The wake path that re-applies `kas_api_key_first` (launcher.py line 793) is tested by `TestWakeReappliesKasPrecedence`.
