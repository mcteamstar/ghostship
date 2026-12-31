# Proposal

## Why

The indy-0170 review of release 0.17.0 found that the KAS sign-in and launch paths have almost no tests. The api-key precedence flag, credential propagation to running crews, the route-level 409 and 400 guards, and the startup sweep of orphaned login containers all run unchecked. This change adds those tests. It changes no product behavior.

## What Changes

- Add unit tests for the `kas_api_key_first` override in generated crew config, for `_propagate_credential`, for the 409 guards in the Kiro login POST handler, for the 400 on a missing start URL or region, for the startup sweep of orphaned `ga-login-*` containers, and for the `subagent_timeout_secs` write.
- Add integration tests for the KAS login routes against an in-process fake KAS gateway, for the launch path (vault install and api-key precedence), and for the readiness guard.
- Add `test_kiro_profile_login.py` to the offline integration list once it is hermetic. Make the isolated e2e suite skip with a clear reason when its environment variables are missing, instead of failing at import.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. This change adds tests only and changes no requirements. It sets `skip_specs: true`.

## Impact

- `tests/unit/test_kas_login_api.py`, `tests/unit/test_kas_login_flow.py`, `tests/unit/test_lifecycle.py`
- `tests/integration/test_kiro_profile_login.py`, `tests/integration/test_profile_launch_flow.py`, and a new fake KAS gateway fixture under `tests/`
- `tests/conftest.py` (offline integration list)
- `tests/e2e/isolated/test_service.py` (module-level environment reads at lines 27 to 30)
- Source code is read, not changed. If a new test exposes a defect, the defect is recorded as a follow-up and is not fixed in this change.
