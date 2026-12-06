# Proposal

## Why

The release review found specific gaps after accounting for existing gateway, auth, and Podman CI coverage. Captain order/stop and reading a supplied file through a dispatched crew also lack a required end-to-end assertion.

## What Changes

- Add focused tests for uncovered gateway recovery branches, bearer throttle configuration, and security helper behavior. Ensure registered credentials are redacted from both emitted and returned audit events.
- Use the isolated TRN-381 stack to verify Captain order/stop and a supplied file read by a dispatched crew.
- Express coverage in terms of observable results and reuse the existing workflows and fixtures.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `testing/crew-gateway` aligns the test contract with CrewGatewayClient and adds the missing recovery cases.
- `testing/auth-middleware` covers bearer throttle configuration and the secret, redaction, and audit helpers.
- `testing/captain` adds a service-level Captain order/stop check.
- `testing/file-transfer` adds a service-level seeded dispatch check.

## Impact

Existing Python tests and the isolated PR E2E harness from TRN-381. The unit and integration coverage is independent; the Captain and seeded-file flows extend that existing harness.
