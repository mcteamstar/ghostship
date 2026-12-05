# Design

## Context

The live Carrier Portal uses Caddy's default forwarding sanitization and publishes the edge port while authenticated Transport is reached over a private network. TRN-339 specifies the configured CIDR contract for request-volume limiting. TRN-379 uses verified Portal-owned identity for dashboard failed-key throttling.

## Goals / Non-Goals

Keep standard Portal and custom proxy installs working and preserve per-client throttle buckets. The dashboard login limiter and existing request-volume bucket policy stay in their own scopes.

## Decisions

1. Resolve proxy provenance from the socket peer and, for standard Portal traffic, the existing Transport-authenticated channel. Recognize Portal-owned client and scheme values only with verified provenance. Reuse the existing dashboard identity validation where appropriate. Keep request-volume key construction consistent with TRN-339.
2. Apply the same forwarding metadata contract to the installer-generated Portal routes and the per-crew dashboard routes registered at runtime. Portal overwrites the metadata sent to Transport with its observed address and scheme. Keep the metadata and Transport proof out of external responses and upstream crew requests. Preserve existing bearer, dashboard session, and internal-route authorization independently of forwarding identity.
3. Treat direct ASGI HTTPS as authoritative. On a direct HTTP hop, use a recognized forwarded scheme only with verified provenance. Keep redirect behavior, HSTS conditions, and the health exemption in the existing middleware.

## Risks / Trade-offs

- Standard Portal normally needs no operator CIDR configuration. Preserve it by authenticating the Portal hop rather than default-trusting a whole container subnet.
- Custom proxies must send sanitized forwarding information and match the configured CIDR. Cover direct fallback and Portal behind TLS termination so the patch neither pools clients nor introduces redirect loops.

## Migration Plan

Reuse the existing trust configuration and managed Portal installation. Update and verify the generated Portal config with Transport in the same rollout. Existing custom proxy operators keep their CIDR settings.
