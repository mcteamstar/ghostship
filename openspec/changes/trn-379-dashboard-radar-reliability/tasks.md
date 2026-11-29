# Tasks

## 1. Use trusted client identity for dashboard throttling

- [ ] 1.1 Update `bin/lib/caddy_install.py`'s `/dashboard/*` proxy route to overwrite `X-Ghostship-Client-IP`; use that value in Transport only after `X-Transport-Token` validation, and verify forged browser headers are replaced and separate Portal clients receive distinct throttle buckets.
- [ ] 1.2 Pass `network.trusted_proxy_cidr` through `ComposeConfig` as `GA_TRUSTED_PROXY_CIDR`; resolve custom-proxy XFF only for configured peers and validate the selected IPv4/IPv6 address, verifying untrusted or malformed values fall back to the peer.
- [ ] 1.3 Add regression coverage for Portal header replacement, token-validation ordering, custom CIDR propagation, malformed-address fallback, and peer fallback; verify dashboard login and Compose generation test suites pass against both the dashboard-login and installation spec deltas.

## 2. Align Radar mailbox request timing with the proxy

- [ ] 2.1 Give mailbox-history browser requests a 20-second route-specific timeout while retaining the 10-second default elsewhere; verify a delayed history response within budget renders and ordinary API requests keep their existing timeout.
- [ ] 2.2 Verify proxy timeout and unreachable responses render the unavailable state with retry rather than an empty mailbox using Radar UI tests.

## 3. Make copy feedback follow the latest click

- [ ] 3.1 Add per-button operation generations and cancel superseded feedback timers, including on unmount; verify out-of-order clipboard completions and earlier timer expiry cannot replace or clear newer feedback.
- [ ] 3.2 Add focused CopyButton tests for successive clicks, clipboard failures, and cleanup; verify the Radar component test suite passes.
