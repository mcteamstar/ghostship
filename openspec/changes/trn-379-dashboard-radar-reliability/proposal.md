# Proposal

## Why

Dashboard login attempts routed through one Portal peer can share a throttle bucket, so one user's mistakes may block other users. Radar also has a shorter browser timeout than its mailbox proxy and a race between overlapping clipboard operations, producing misleading or stale UI feedback.

## What Changes

- Give Portal-proxied dashboard requests a sanitized client identity, use it only on authenticated Portal traffic, and otherwise use the peer address. Pass the existing `network.trusted_proxy_cidr` setting through generated Compose for custom proxy deployments.
- Give mailbox-history requests a browser timeout that allows the proxy's configured upstream request to finish, and show a consistent timeout state.
- Make CopyButton feedback safe when clipboard writes overlap or resolve out of order.
- Add focused tests for proxy identity, timeout handling, and asynchronous copy feedback.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `installation`: generated Transport Compose must pass through the configured trusted-proxy CIDRs.
- `transport/dashboard-login`: trusted proxy traffic must retain per-client throttle identity without trusting client-supplied forwarding headers.
- `transport/radar-ui`: mailbox request timeout and copy confirmation behavior must remain correct under slow or overlapping operations.

## Impact

Affected areas include `bin/lib/caddy_install.py`'s `/dashboard/*` proxy route, `bin/lib/compose.py`, `transport/dashboard.py`, trusted-proxy identity helpers, `radar/server.py`, `radar/web/src/api/request.ts`, `radar/web/src/components/CopyButton.tsx`, and dashboard/Radar tests. The change builds on the completed TRN-339 trusted-proxy contract and leaves its general rate-limit behavior intact.
