# Proposal

## Why

The current PR workflow runs unit, UI component, integration, Podman, and install-smoke jobs, but it does not gate the repository's live E2E suites. As a result, authenticated dashboard success, batch and bundle/diff flows, and a real-browser Radar mailbox path can regress without a PR failure.

## What Changes

- Add a deterministic E2E lane that runs in PR CI against an isolated local stack and disposable test data, using a test-only crew image with a local fake ACP agent rather than a provider-backed model.
- Exercise a successful keyed dashboard session through Portal instead of treating an expected unauthenticated `401` as sufficient coverage.
- Cover batch dispatch and bundle/diff evacuation through the running transport.
- Add a real-browser Radar smoke path for authenticated mailbox history and its loading, success, and failure states.
- Keep tests independent of production fleet access and provider-authenticated model dispatch; failures must fail the PR job.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `testing/workflow`: critical service-level E2E flows must run in a deterministic PR-gated CI environment.

## Impact

Affected areas include `.github/workflows/test.yml`, the E2E harness and fake ACP crew fixture under `tests/e2e/`, Radar browser tests, and the isolated Podman-backed CI setup. This extends TRN-332's completed integration and install-smoke coverage without duplicating those checks.
