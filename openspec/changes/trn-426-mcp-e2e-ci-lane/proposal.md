# Proposal

## Why

The MCP tool surface (`test_transport_e2e.py` and `test_transport_e2e_extended.py`)
has no CI coverage. The isolated lane already covers the HTTP portal and browser UI
via `test_service.py` and Playwright. The gap is the JSON-RPC transport layer: auth
gate, crew lifecycle (launch/nuke), supply/evac, response schemas, error paths,
schedule tool, and dashboard proxy. These tests exist and pass locally but never run
automatically — regressions in this layer would only surface during manual pre-deploy
testing.

Adding a filtered pytest invocation to the isolated CI lane against the disposable
stack covers this gap. Tests that require real AI backend behaviour (the steer test,
the backend reauth cycle) are explicitly excluded; everything else runs deterministically
against the fake-acp fixture.

## What Changes

- Add a filtered `pytest tests/e2e` invocation at the end of `tests/e2e/isolated/run.sh`
  pointing `GHOSTSHIP_E2E_URL` and `GHOSTSHIP_E2E_API_KEY` at the disposable stack,
  excluding `TestSteerTool` and `TestBackendReauthCycle` with `-k "not steer and not
  reauth"`
- The existing warm-up dispatch in `setUpModule` will fire against the fake-acp backend;
  verify it doesn't add unreasonable overhead to the CI job duration
- Update the isolated-e2e job timeout in `test.yml` to account for the additional test
  duration

## Capabilities

### New Capabilities
_None._

### Modified Capabilities
- `testing/workflow` — the MCP transport layer (auth, lifecycle, supply/evac, schemas,
  errors, schedule, dashboard proxy) is now part of the CI-verified behavior contract

## Impact

- `tests/e2e/isolated/run.sh` — add filtered pytest invocation
- `.github/workflows/test.yml` — extend isolated-e2e job timeout
