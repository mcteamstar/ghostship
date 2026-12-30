# Design

## Context

Release 0.17.0 adds the KAS sign-in path (`transport/login.py`, `transport/kiro_signin.py`) and the api-key precedence flag. The flag is set at `transport/launcher.py` lines 793 and 1049 and written into the crew config at `transport/lifecycle.py` line 1275. Existing tests cover the poll states at unit level. The Kiro profile routes have one integration file, which stubs out `_propagate_credential` and `_forget_kiro_signin_state`.

The indy-0170 cross-check found:
- `kas_api_key_first` has no test references (H2).
- `_propagate_credential` runs on sign-in completion (`transport/login.py` line 1349) and has no real test (H3).
- The 409 guards in `_handle_login_post` (`transport/login.py` lines 1199 to 1221) have no 409 assertion (M5).
- The startup sweep of `ga-login-*` containers (`transport/lifecycle.py` lines 1032 to 1047) has no test (M8).
- The KAS login routes have no integration test (M6). The launch path has no integration test for vault install or api-key precedence (M7).
- `tests/conftest.py` lists three offline integration files, not `test_kiro_profile_login.py` (L7).
- The isolated e2e suite reads `GHOSTSHIP_E2E_URL` and `GHOSTSHIP_E2E_API_KEY` at module level (`tests/e2e/isolated/test_service.py` lines 27 to 30) (M4).

## Goals / Non-Goals

**Goals:**
- Cover each finding with a behavior test that fails if the behavior regresses.
- Keep the tests hermetic: no network, no real Podman, no real Identity Center.

**Non-Goals:**
- No product behavior change. Defects that the new tests expose are recorded as follow-ups.
- The KAS login rulings are decided (see the KAS login rulings pylon). Tests for the region rule assert the decided rule.

## Decisions

### D1. Test through the public routes with existing fakes

Route tests use Starlette's `TestClient` with `FakePodmanClient` from `tests/fakes.py`, following `tests/integration/test_kiro_profile_login.py`. No new mocking framework.

### D2. A small in-process fake KAS gateway

The integration fixture answers only the endpoints the transport calls: device start, poll, cancel, and the status route. It returns scripted states (pending, choose_profile, authorized, expired, error) per test.

### D3. Assert the generated override, not the helper

The api-key precedence tests assert `agent_overrides["kas_api_key_first"]` in the generated config (`transport/lifecycle.py` line 1275) for an api-key Kiro crew and for a sign-in crew. They drive both callers in `transport/launcher.py` (lines 793 and 1049).

### D4. The isolated suite skips with a reason

Replace the module-level `os.environ[...]` reads in `tests/e2e/isolated/test_service.py` with a skip that names the missing variable. `pytest tests/` then reports skips instead of a collection error.

## Risks / Trade-offs

- Tests that assert private helpers break on refactor. Assert observable outcomes (stored credential, container state, HTTP status) where possible. Keep `_propagate_credential` stubbed only in tests that do not need it.
- The fake gateway can drift from the real KiroCrew 0.17.x gateway. Its response shapes come from the TRN-440 research notes and the existing login tests. A live check belongs to TRN-440 task 8.3, not to this change.
