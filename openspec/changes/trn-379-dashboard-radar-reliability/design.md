# Design

## Context

See `proposal.md` and the spec deltas. Dashboard's failed-key throttle currently keys by `request.client.host`, which is the shared Portal peer for proxied users. The outer `RateLimitMiddleware` is a separate request-volume limiter: `/dashboard/login` and `/dashboard/auth` use its 600/60 `dashboard_auth` bucket. It runs before the route handler and follows the existing source-IP rules. `GA_TRUSTED_PROXY_CIDR` is parsed from config but is absent from generated Transport Compose, and operator docs explicitly say this setting is inert on a stock install. Radar's browser uses a global 10-second request timeout while its mailbox-history proxy allows 15 seconds; CopyButton updates feedback after asynchronous clipboard writes without ordering guards.

## Goals / Non-Goals

**Goals:**
- Keep failed-key lockout buckets separate for clients reaching the standard Portal while rejecting client-supplied spoofed identity headers.
- Make configured trusted-proxy behavior available in generated Compose for custom proxy deployments.
- Keep mailbox history requests alive for the proxy's request window and make copy feedback latest-operation-wins.

**Non-Goals:**
- Change API-key auth, session lifetime, endpoint rate-volume limits, or the established `RateLimitMiddleware` source-resolution contract. The request-volume limiter remains separate from failed-key lockout; configured trusted CIDRs continue to affect its source resolution for all rate-limited endpoints.
- Change timeouts for every Radar route or replace the clipboard API.

## Decisions

1. **Use a Portal-owned identity only for failed-key lockout.** The standard `/dashboard/*` route is proxied by `bin/lib/caddy_install.py`'s `misc_route`. Caddy overwrites `X-Ghostship-Client-IP` with the address it observes. `TransportSecretMiddleware` is the outermost gate, so `DashboardGate` consumes that value only after validating `X-Transport-Token`; a browser-supplied header is never trusted. The outer request-volume limiter does not consume this header. With the default empty CIDR setting it remains keyed by the Portal peer; when an operator configures `network.trusted_proxy_cidr`, the existing XFF source resolver applies to all request-volume endpoints.
2. **Honor configured custom proxies through the existing CIDR policy.** Pass `network.trusted_proxy_cidr` through `ComposeConfig` to `GA_TRUSTED_PROXY_CIDR` in generated Transport Compose. `DashboardGate` accepts the first XFF address only when the direct peer is in those configured CIDRs and the address parses as IPv4 or IPv6; otherwise it uses the socket peer. The generic `RateLimitMiddleware` keeps its existing source-resolution behavior, so trusted proxies must continue to sanitize XFF as documented. Update the example and configuration docs to remove the obsolete statement that this setting is not passed through.
3. **Use a route-specific browser timeout.** Keep the 10-second default for ordinary Radar API calls. Give mailbox history a 20-second browser budget, which leaves room for the proxy's 15-second upstream timeout and response serialization. A proxy timeout remains an unavailable mailbox state with retry.
4. **Guard clipboard feedback with an operation generation.** Increment a per-button generation for each click. Only the latest generation may set feedback or schedule its clear timer. On unmount, invalidate pending generations and cancel the current timer so an unresolved clipboard promise cannot update the removed control.

## Risks / Trade-offs

- **[A forwarded identity header is spoofed through Portal]** → Portal overwrites it on every proxied request; tests submit forged browser headers and verify the authenticated peer's address is used.
- **[A trusted proxy supplies an invalid address]** → Validate the selected Portal/XFF address before keying the throttle and fall back to the socket peer on malformed values.
- **[Custom proxy configuration is missing or broad]** → Empty CIDR keeps direct-peer behavior. A configured CIDR enables the existing XFF source behavior across request-volume limiters, so docs and the example explain the endpoint-wide effect and require sanitized, controlled proxy peers.
- **[20 seconds feels slow when the proxy is unhealthy]** → The proxy's 15-second bound still ends the request; Radar then shows the existing unavailable state and retry.

## Migration Plan

No state migration is needed. The Portal header and Compose environment are internal configuration changes. Existing deployments can continue with the direct-peer fallback; custom-proxy operators can set the existing `network.trusted_proxy_cidr` configuration.
