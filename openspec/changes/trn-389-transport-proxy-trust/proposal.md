# Proposal

## Why

Transport applies the trusted-proxy CIDR contract to request-volume limiting, while bearer failure throttling, denial audits, and HTTPS detection accept forwarded headers without the same provenance checks. Carrier's standard Portal route already sanitizes those headers at the edge. Transport should enforce the boundary consistently for its other ingress paths.

## What Changes

- Apply a common trust decision before using forwarded client addresses or schemes in Transport authentication and security middleware.
- Preserve separate client attribution and the external scheme through standard Portal, including installs with no custom CIDRs configured.
- Keep direct traffic and operator-configured proxies working with deterministic fallbacks for invalid or untrusted metadata.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `transport/rate-limiting` defines trusted source attribution for bearer failure throttling and denied-request audit events.
- `transport/security-headers` limits forwarded scheme use to verified proxies.
- `testing/auth-middleware` updates the coverage contract for trusted forwarded identity and schemes.

## Impact

Transport auth middleware and setup, Portal proxy configuration, and regression tests. Builds on TRN-339 and the verified Portal identity contract in TRN-379.
