# Design

## Context

Carrier reproduced the same in-crew 403 on Kiro and Codex. The existing cookie authenticated on `::1` but failed on `127.0.0.1`. On the same crew, curl minted on IPv6 using localhost while Python's localhost lookup yielded IPv4. Minting on literal IPv4 made the IPv4 task list return 200. Both Indy and Sweepy use the same crew-local helper.

## Goals / Non-Goals

Support both loopback families inside crew containers on Linux and macOS Podman. Preserve gateway IP binding and the fixed helper destination. Keep external Caddy routes, host port publishing, and browser sessions out of scope.

## Decisions

- Probe the fixed gateway port from inside the crew with literal addresses, no proxy, bounded timeouts, and no redirects. Try IPv4 first for new sessions. Reuse a validated existing pair until it needs refresh. If the family changes, mint a fresh token and cookie on the new address. Verify the cookie using a read-only list call on that literal.
- Define a versioned crew-local session record containing the address and cookie. Install the matching managed spawn helper in retained crews before using the new record. Validate the address against a two-value allowlist, bracket IPv6 URLs, and keep port and path fixed. Preserve redirect rejection, proxy bypass, and the existing configured Origin behavior.
- Use one per-crew provisioning path for launch, wake, refresh, and Captain preflight. Check the internal session before both first dispatch and continuation, including for an already running crew whose gateway health check succeeds. Treat cookie-only registry entries or old helper versions as migration cases.
- Serialize provisioning per crew. Validate the new pair with a read-only list request, publish the complete versioned file atomically with mode 0600, then record the same pair in the registry. Remove Captain's independent rewrite from cached cookie state. A publish or registry update failure holds dispatch. The next preflight reconciles the live file and registry before dispatch can resume. Diagnostics omit credentials.
- Make IPv4 and IPv6 fallback a provisioning operation only. Do not retry a mutating request against a second address. If neither address works, expose a specific internal-session error and allow a later recovery attempt.

## Risks / Trade-offs

Both the registry and the in-crew helper can outlive a transport upgrade. Validate the upgrade path with an existing volume and make the helper/state migration explicit. Keep the external transport cookie separate from crew-local state.
