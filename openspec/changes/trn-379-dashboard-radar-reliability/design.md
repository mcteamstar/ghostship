# Design

## Context

See `proposal.md` and the spec deltas. Dashboard login currently throttles by `request.client.host`, which is the shared Portal peer for proxied users. `GA_TRUSTED_PROXY_CIDR` is parsed from config but is absent from generated Transport Compose. Radar's browser uses a global 10-second request timeout while its mailbox-history proxy allows 15 seconds; CopyButton updates feedback after asynchronous clipboard writes without ordering guards.

## Goals / Non-Goals

**Goals:**
- Keep separate dashboard throttle buckets for clients reaching the standard Portal while rejecting client-supplied spoofed identity headers.
- Make configured trusted-proxy behavior available in generated Compose for custom proxy deployments.
- Keep mailbox history requests alive for the proxy's request window and make copy feedback latest-operation-wins.

**Non-Goals:**
- Change API-key auth, session lifetime, or the established general rate-limit contract.
- Change timeouts for every Radar route or replace the clipboard API.

## Decisions

1. **Use a Portal-owned client identity for the standard path.** The standard `/dashboard/*` routes are proxied by `bin/lib/caddy_install.py`'s `misc_route`. Caddy will overwrite an internal `X-Ghostship-Client-IP` header there with its network peer address. The transport will use it only after the existing outer `X-Transport-Token` middleware validates the request; a browser-supplied header is never trusted. This avoids relying on the dynamic address of the external `ga-portside` network.
2. **Honor configured custom proxies through the existing CIDR policy.** Pass `network.trusted_proxy_cidr` through `ComposeConfig` to `GA_TRUSTED_PROXY_CIDR` in generated Transport Compose. A DashboardGate source resolver will accept the first XFF address only when the direct peer is in those configured CIDRs; otherwise it uses the peer. Parse the selected address as IPv4 or IPv6 and fall back to the peer when it is missing or malformed. Do not change the general rate-limit middleware or use the audit-only `_request_source` helper as a throttle identity.
3. **Use a route-specific browser timeout.** Keep the 10-second default for ordinary Radar API calls. Give mailbox history a 20-second browser budget, which leaves room for the proxy's 15-second upstream timeout and response serialization. A proxy timeout remains an unavailable mailbox state with retry.
4. **Guard clipboard feedback with an operation generation.** Increment a per-button generation for each click. Only the latest generation may set feedback or schedule its clear timer; cancel prior timers on a new click and on unmount.

## Risks / Trade-offs

- **[A forwarded identity header is spoofed through Portal]** → Portal overwrites it on every proxied request; tests submit forged browser headers and verify the authenticated peer's address is used.
- **[A trusted proxy supplies an invalid address]** → Validate the selected Portal/XFF address before keying the throttle and fall back to the socket peer on malformed values.
- **[Custom proxy configuration is missing or broad]** → Empty CIDR keeps direct-peer behavior; docs continue to require only sanitized, controlled proxy peers.
- **[20 seconds feels slow when the proxy is unhealthy]** → The proxy's 15-second bound still ends the request; Radar then shows the existing unavailable state and retry.

## Migration Plan

No state migration is needed. The Portal header and Compose environment are internal configuration changes. Existing deployments can continue with the direct-peer fallback; custom-proxy operators can set the existing `network.trusted_proxy_cidr` configuration.
