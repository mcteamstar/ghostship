# Portal (Caddy Reverse Proxy)

Ghostship runs a Caddy container (`ga-portal`) as its TLS terminator, edge auth gate, and dashboard port router. It is a required component — `install.sh` always starts it.

## How it works

```
  External traffic
       │
  [ga-portal :<network.port>]          (ga-portside network)
       │
       ├── /              ──── forward_auth ──▶ ga-radar (Radar dashboard)
       ├── /api/crews*    ──── forward_auth ──▶ ga-radar
       ├── /mcp*          ──── Bearer check ──▶ ga-transport
       ├── /files/*       ──── Bearer check ──▶ ga-transport
       ├── /crews/*/dashboard (POST/DELETE) ── Bearer check ──▶ ga-transport
       ├── /health        ──────────────────▶ ga-transport
       ├── /dashboard/*   ──────────────────▶ ga-transport
       │
       └── :64058–64121   ──── forward_auth ──▶ ga-transport
                               (per-crew KC dashboards, added/removed live)
                                       │ (ga-starboard network)
                              [gs-alpha:5476]  [gs-beta:5476]  ...
```

Two routing tiers:

1. **Main listener (`network.port`, default 64057)** — static config written at install time. Covers MCP, files, health, auth, the Radar fleet dashboard (`/`), and the fleet API (`/api/crews`).
2. **Per-crew dashboard ports (64058–64121)** — one Caddy server per port, added/removed live via the Caddy admin API on `launch`/`nuke`.

### Caddy admin API boundary

Transport manages per-crew Caddy routes through `/run/ga-portal-admin/admin.sock` on the dedicated `ga-portal-admin` Podman volume. Caddy mounts that volume read-write; Transport mounts it read-only. The socket is created with mode `0600`. Radar and crew containers do not mount the volume, and Caddy does not listen for admin requests on TCP port 2019 or publish that port to the host. The portal's public listeners and dashboard routes continue to use the existing `ga-portside` network and published ports.

The current Caddy and Transport images run as UID/GID `0:0` inside rootless Podman and map to the same host identity, so the owner-only socket is usable by both containers. Re-check this assumption if either service image changes its runtime identity.

When upgrading an existing install, rerun `ghostship install` so it regenerates the Compose file and Caddy config with the socket volume. Transport restores persisted per-crew routes through the socket when it starts.

## Radar fleet dashboard

`GET /` serves the Radar SPA — a browser view of all crews without requiring an MCP session. See [radar.md](radar.md) for full documentation.

Radar runs as its own container (`ga-radar`) on `ga-portside`. Caddy proxies `/` and `/api/crews*` to `ga-radar:8080`; Radar in turn calls `ga-transport`'s internal `/internal/crews` endpoint using the shared transport secret.

## Dashboard proxy (per-crew KC)

When a crew is launched with `dashboard=True`, the transport allocates a port from `GA_DASHBOARD_PORT_RANGE_START`–`GA_DASHBOARD_PORT_RANGE_SIZE` and registers it with Portal.

```
Browser → host:64058
        → forward_auth → /dashboard/auth (valid gs_session?)
        → reverse_proxy → ga-transport:64057/crews/{crew_id}/ui/{path}
        → transport injects mc_token_5476 cookie → gs-{crew_id}:5476
```

Key properties: Portal owns all port bindings. Caddy only talks to `ga-transport:64057` — it has no network path to crew containers. The transport injects and re-mints the crew session cookie. TLS behavior follows `GA_PORTAL_TLS_MODE` (`off` by default). WebSocket connections are proxied. SPA navigation works.

### Crew UI and REST API routes

The transport serves two proxy families for each crew. Both wake a stopped crew before forwarding, and both inject the crew's `mc_token_5476` session cookie.

| Route | Methods | Auth | Notes |
|---|---|---|---|
| `/crews/{crew_id}/ui` and `/crews/{crew_id}/ui/{path}` | GET | Browser traffic passes Portal's `forward_auth` dashboard session check first. With `GA_API_KEY` set, a direct call needs `Authorization: Bearer <key>`, or it gets HTTP 401. | Browser-facing. Serves the crew's dashboard UI from the root of its gateway. An unknown crew returns HTTP 404. |
| `/crews/{crew_id}/api/{path}` | GET, POST, PUT, PATCH, DELETE | With `GA_API_KEY` set, `Authorization: Bearer <key>` is required, or the call gets HTTP 401. | REST calls to the crew gateway. Method, path, query, and body pass through unchanged. An unknown crew returns HTTP 404. |

Example REST call through the API route:

```bash
curl -H "Authorization: Bearer $GA_API_KEY" \
  "$GA_HOST_URL/crews/<crew_id>/api/<path>"
```

### Managing dashboard allocation after launch

Portal routes `POST`/`DELETE /crews/{crew_id}/dashboard` to the transport behind the same Bearer check as `/mcp`. Omit the `Authorization` header when `GA_API_KEY` is unset.

```bash
# Allocate a port and register with Portal
curl -sX POST -H "Authorization: Bearer $GHOSTSHIP_API_KEY" \
  http://localhost:64057/crews/my-crew/dashboard | jq
# → {"dashboard_url": "https://..."}

# Release the port
curl -sX DELETE -H "Authorization: Bearer $GHOSTSHIP_API_KEY" \
  http://localhost:64057/crews/my-crew/dashboard | jq
# → {"dashboard_url": null}
```

Portal installs predating this route need `ghostship install` re-run to regenerate `initial-config.json`.

## TLS modes

| Mode | When to use |
|:-----|:------------|
| `off` (default) | Local dev or upstream TLS terminator |
| `internal` | Local dev, homelab, Tailscale — Caddy's built-in CA. Requires one-time `caddy trust`. |
| `tailscale` | Tailscale deployments — real certs for `.ts.net` hostnames. Requires `GA_PORTAL_DOMAIN`. |
| `acme` | Internet-facing — Let's Encrypt. Requires `GA_PORTAL_DOMAIN` and ports 80/443 open. |

### Internal CA trust (one-time)

```bash
caddy trust --ca /path/to/ga-portal-data/_data/caddy/pki/authorities/local/root.crt
```

`install.sh` prints the path. After trusting once, all subsequent crew certs are trusted automatically.

## Auth

`gs_session` cookies are issued by `/dashboard/login` and validated by `/dashboard/auth`. TTL is `GA_PORTAL_SESSION_TTL_SECS` (default 24 h). Sessions are in-memory and reset on transport restart.

When `GA_API_KEY` is set, dashboard HTTP requests and WebSocket handshakes require one valid, unexpired `gs_session` cookie. Caddy's HTTP `forward_auth` check is an edge gate; Transport repeats the session check on its HTTP UI proxy before waking or connecting to a crew. This also rejects direct internal requests that carry the shared transport secret but no dashboard session. Caddy's WebSocket route bypasses its HTTP `forward_auth` subrequest so the upgrade can pass through; the transport validates the session before looking up or connecting to the crew. Browser handshakes must also have an `Origin` matching the external scheme, configured dashboard hostname, and dashboard port. Caddy overwrites private portal host metadata and sends it with the portal transport secret. The expected scheme comes from the configured portal TLS mode or, when TLS mode is `off`, the scheme in `GA_HOST_URL` (HTTP by default). Client-supplied forwarding headers do not establish the origin. Configure `GA_HOST_URL` with the external scheme and hostname when TLS is terminated before Caddy; configure `GA_HOST_URL` or `GA_PORTAL_DOMAIN` when the hostname differs from the portal's published host.

When another proxy sits in front of Caddy, add only that proxy's CIDRs to `GA_TRUSTED_PROXY_CIDR`. Caddy uses `X-Forwarded-For` and `X-Forwarded-Proto` from those immediate peers to preserve client attribution and the observed request scheme. The upstream proxy must sanitize/append `X-Forwarded-For` and set `X-Forwarded-Proto`. `GA_HOST_URL` still defines the expected browser Origin when TLS terminates before Caddy.

For upstream TLS termination, configure `network.host_url` with the external
HTTPS URL and set `network.trusted_proxy_cidr` to the immediate proxy's trusted
CIDR. Have that proxy set `X-Forwarded-Proto: https` and sanitize
`X-Forwarded-For` before forwarding traffic to Portal.

Authenticated non-browser WebSocket clients may omit `Origin`, but they still need the session cookie. When `GA_API_KEY` is unset, dashboard HTTP and WebSocket access needs no dashboard session, but a browser `Origin` is still checked: a WebSocket handshake whose `Origin` is not the dashboard itself is refused, so other web pages cannot hijack a crew's live session. The portal-to-transport shared secret remains an internal gate when configured.

KiroCrew's own CSRF check only accepts the crew gateway's loopback origin. The transport rewrites `Origin` to that value on dashboard HTTP requests only when it is verifiably the dashboard (same scheme, an allowed host, a dashboard-range port, and matching portal host metadata); any other `Origin` is forwarded unchanged and KiroCrew rejects it. For a loopback install, `localhost` and `127.0.0.1` are both accepted as dashboard hosts.

`POST`/`DELETE /crews/{crew_id}/dashboard` are operator endpoints and refuse any request carrying an `Origin` header (a browser), so a web page cannot allocate or release dashboards cross-site.

When `GA_API_KEY` is set, `/mcp*` requires `Authorization: Bearer <key>`. Valid presigned `/files/*` URLs authenticate with their HMAC signature and expiry instead, so they do not require the API key. Unsigned file requests use the bearer-protected route. Caddy rejects invalid bearer tokens before they reach the transport.

### Auth upgrade paths

Auth upgrade paths are outside ghostship's supported config. For SSO/OIDC, build a custom `ga-portal` image using [xcaddy](https://github.com/caddyserver/xcaddy) with [caddy-security](https://github.com/greenpau/caddy-security) plugin.

## Firewall

The UI port range must be open from your browser:

```bash
sudo ufw allow 64058:64121/tcp
```

The installer does not modify the host firewall. Add this rule manually when remote browsers need access to the dashboard port range; loopback-only installs do not need an inbound rule.

## Configuration

| Variable | Default | Description |
|:---------|:--------|:------------|
| `GA_PORTAL_TLS_MODE` | `off` | `off` / `internal` / `tailscale` / `acme` |
| `GA_PORTAL_DOMAIN` | _(unset)_ | Hostname for `tailscale` / `acme` modes |
| `PORT` | `64057` | Port Caddy listens on |
| `GA_PORTAL_SESSION_TTL_SECS` | `86400` | `gs_session` cookie TTL (seconds) |
| `GA_DASHBOARD_PORT_RANGE_START` | `64058` | First port in the dashboard range |
| `GA_DASHBOARD_PORT_RANGE_SIZE` | `64` | Number of ports in the dashboard range |

See [configuration.md](configuration.md) for the full variable reference.

> **Route reference:** Fetch `GET /openapi.json` (no auth required) from the running transport for the authoritative list of all HTTP routes.
