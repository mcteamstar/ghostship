# Proposal

## Why

Dashboard's failed-API-key throttle identifies browsers by the shared Portal peer, so one user's mistakes can temporarily block other dashboard users. Radar also has a shorter browser timeout than its mailbox proxy and a race between overlapping clipboard operations, producing misleading or stale UI feedback.

## What Changes

- Give the failed-login throttle a sanitized client identity for Portal traffic, used only after Transport validates the Portal token; otherwise use the peer address or a valid forwarded address from a configured trusted proxy. Keep the separate request-volume limiter on its existing identity rules. Passing `network.trusted_proxy_cidr` through generated Compose activates its existing forwarded-address behavior for all rate-limited endpoints when configured.
- Update the operator docs and example config to explain that trusted-proxy CIDRs now reach the Transport process through the stock installer.
- Give mailbox-history requests a browser timeout that allows the proxy's configured upstream request to finish, and show a consistent timeout state.
- Make CopyButton feedback safe when clipboard writes overlap or resolve out of order, including writes that resolve after the button unmounts.
- Add focused tests for proxy identity, Compose configuration and docs, timeout handling, and asynchronous copy feedback.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `installation`: generated Transport Compose must pass through the configured trusted-proxy CIDRs.
- `transport/dashboard-login`: trusted proxy traffic must retain per-client throttle identity without trusting client-supplied forwarding headers.
- `transport/radar-ui`: mailbox request timeout and copy confirmation behavior must remain correct under slow or overlapping operations.

## Impact

Affected areas include `bin/lib/caddy_install.py`'s `/dashboard/*` proxy route, `bin/lib/compose.py`, `transport/dashboard.py`, trusted-proxy identity helpers, `docs/configuration.md`, `config/ghostship.yaml.example`, `tests/unit/test_install.py`, `radar/server.py`, `radar/web/src/api/request.ts`, `radar/web/src/components/CopyButton.tsx`, and dashboard/Radar tests. The change builds on the completed TRN-339 trusted-proxy contract and keeps the failed-login throttle distinct from the existing request-volume limiter.
