# Tasks

## 1. Use trusted client identity for dashboard failed-key throttling

- [x] 1.1 Update `bin/lib/caddy_install.py`'s `/dashboard/*` proxy route to overwrite `X-Ghostship-Client-IP`; use that value in `DashboardGate` only after `X-Transport-Token` validation, and verify forged browser headers are replaced and separate Portal clients receive distinct failed-key throttle buckets.
- [x] 1.2 Pass `network.trusted_proxy_cidr` through `ComposeConfig` as `GA_TRUSTED_PROXY_CIDR`; resolve XFF for `DashboardGate` only from configured peers and validate the selected IPv4/IPv6 address, falling back to the socket peer for untrusted, missing, or malformed values.
- [x] 1.3 Preserve and cover the outer `RateLimitMiddleware` request-volume behavior: its `/dashboard/login` and `/dashboard/auth` 600/60 bucket remains distinct from `DashboardGate` failed-key throttling, and configured trusted CIDRs continue to affect source resolution for all rate-limited endpoints.
- [x] 1.4 Update `docs/configuration.md` and `config/ghostship.yaml.example` to remove the obsolete claim that `network.trusted_proxy_cidr` is inert on stock installs, and document its endpoint-wide effect on request-volume limiter source resolution and the need for trusted proxies to sanitize XFF.
- [x] 1.5 Add regression coverage for Portal header replacement, transport-token validation ordering, custom CIDR propagation, malformed-address fallback, and peer fallback. Update installation docs/config tests (including the stale assertion in `tests/unit/test_install.py`) and test generated Compose with both empty and configured CIDRs.

## 2. Align Radar mailbox request timing with the proxy

- [x] 2.1 Give mailbox-history browser requests a 20-second route-specific timeout while retaining the 10-second default elsewhere; verify a delayed history response within budget renders and ordinary API requests keep their existing timeout.
- [x] 2.2 Verify proxy timeout and unreachable responses render the unavailable state with retry rather than an empty mailbox using Radar UI tests.

## 3. Make copy feedback follow the latest click

- [x] 3.1 Add per-button operation generations and cancel superseded feedback timers, including on unmount; invalidate pending operations so clipboard promises resolving after unmount cannot update feedback or schedule timers.
- [x] 3.2 Add focused CopyButton tests for successive clicks, out-of-order clipboard completions, clipboard failures, and unmount cleanup; verify the Radar component test suite passes.
