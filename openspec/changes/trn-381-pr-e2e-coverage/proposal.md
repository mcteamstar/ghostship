# Proposal

## Why

The current PR workflow runs unit, UI component, integration, Podman, and install-smoke jobs, but it does not gate the repository's live E2E suites. As a result, authenticated dashboard success, batch and bundle/diff flows, and a real-browser Radar mailbox path can regress without a PR failure.

## What Changes

- Add a deterministic E2E lane that runs in PR CI against an isolated local stack and disposable test data, using a test-only crew image with a local fake ACP agent rather than a provider-backed model.
- Exercise a successful keyed dashboard session through Portal instead of treating an expected unauthenticated `401` as sufficient coverage.
- Cover batch dispatch and bundle/diff evacuation through the running transport.
- Add a real-browser Radar smoke path for authenticated mailbox history, including loading, success, an unavailable response, and recovery through retry.
- Keep tests independent of production fleet access and provider-authenticated model dispatch; failures must fail the PR job.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `testing/workflow` defines deterministic PR-gated service flows and distinguishes isolated fixtures from the existing live-fleet modules.

## Impact

Affected areas include `.github/workflows/test.yml`, the E2E harness and fake ACP crew fixture under `tests/e2e/`, Radar browser tests, and the isolated Podman-backed CI setup. This extends TRN-332's completed integration and install-smoke coverage without duplicating those checks.
