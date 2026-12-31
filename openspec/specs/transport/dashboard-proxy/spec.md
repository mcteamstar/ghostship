# transport/dashboard-proxy Specification

## Purpose

Defines the port-based routing model for crew dashboard UIs: each crew launched with `dashboard=True` gets a dedicated port. `ga-portal` (Caddy) is always present (TRN-103) and binds those ports, routing traffic through the transport's cookie-injecting proxy endpoint to the crew gateway. Dashboard access is unconditional — `launch(dashboard=True)` SHALL NOT be gated on any `GA_PORTAL_ENABLED` flag.

## Requirements

### Requirement: Authenticate dashboard HTTP proxy clients
When dashboard API-key authentication is enabled, the transport SHALL validate the original client's unexpired and unrevoked dashboard session before proxying an HTTP request to a crew gateway. Possession of `GA_TRANSPORT_SECRET` alone SHALL NOT authorize access to a crew dashboard. When API-key authentication is disabled, the existing open access behavior SHALL remain available.

#### Scenario: HTTP request without a session is rejected
- **WHEN** an HTTP request reaches `/crews/{crew_id}/ui` on a keyed installation without a valid `gs_session` cookie
- **THEN** the transport returns HTTP 401 and does not connect to the crew gateway

#### Scenario: Internal token alone does not authorize dashboard access
- **WHEN** an internal caller presents a valid `X-Transport-Token` but no valid dashboard session
- **THEN** the transport returns HTTP 401 and does not proxy the request

#### Scenario: Valid dashboard session permits HTTP proxying
- **WHEN** an HTTP request reaches `/crews/{crew_id}/ui` on a keyed installation with a valid dashboard session
- **THEN** the transport proxies the request to the crew gateway

#### Scenario: Open installation preserves existing access
- **WHEN** API-key authentication is disabled
- **THEN** the UI proxy continues to accept requests without a dashboard session

### Requirement: Dashboard routing mode

Dashboard routing SHALL remain port-based: each crew UI is served at a dedicated port from the dashboard port range, because the KiroCrew SPA requires a root origin. Path-prefix and subdomain routing SHALL NOT be used. Dashboard access SHALL NOT be gated on any `GA_PORTAL_ENABLED` flag.

#### Scenario: Dashboard access is unconditional

- **WHEN** `launch(dashboard=True)` is called and `ga-portal` is running
- **THEN** a port is allocated from the dashboard port range, the crew is registered with Portal, and a `dashboard_url` is returned
- **THEN** no `GA_PORTAL_ENABLED` flag is read or honoured

#### Scenario: Dashboard requires Portal

- **WHEN** `launch(dashboard=True)` is called and `ga-portal` is healthy
- **THEN** a port is allocated and the crew is registered with Portal; there is no `GA_PORTAL_ENABLED=false` branch and no error is returned on that basis
- **THEN** if Caddy registration itself fails, `launch` logs a warning but still returns `dashboard_url` (registration failure is non-fatal)

#### Scenario: Caddy-mode dashboard access

- **WHEN** crew `alpha` is launched with `dashboard=True`
- **THEN** the crew dashboard is accessible at the crew's dedicated port (e.g. `http://<host>:64058/`)
- **THEN** Caddy binds that port and routes to `ga-transport:{PORT}/crews/alpha/ui/`
- **THEN** `launch` returns a `dashboard_url` of the form `<scheme>://<host>:<port>/`

#### Scenario: dashboard_url shape reflects TLS mode

- **WHEN** `GA_PORTAL_TLS_MODE=off`
- **THEN** `dashboard_url` uses `http://`
- **WHEN** `GA_PORTAL_TLS_MODE` is `internal`, `tailscale`, or `acme`
- **THEN** `dashboard_url` uses `https://`

#### Scenario: Port range defaults
- **WHEN** `GA_DASHBOARD_PORT_RANGE_START` and `GA_DASHBOARD_PORT_RANGE_SIZE` are not set
- **THEN** the range starts at port 64058 and spans 64 ports (64058 to 64121)

### Requirement: Per-crew dashboard routing when Portal enabled

`ga-portal` SHALL route dashboard traffic through transport `/crews/{crew_id}/ui/`, which injects `mc_token_5476` and proxies HTTP and WebSocket. Only transport may connect to the crew gateway, preserving its IP-bound session cookie.

#### Scenario: Dashboard request via Portal is authenticated

- **WHEN** a browser requests a crew dashboard port (e.g. `http://host:64058/`)
- **THEN** `ga-portal` proxies to `ga-transport:{PORT}/crews/{crew_id}/ui/`
- **THEN** the transport injects `Cookie: mc_token_5476=<crew_token>` on the forwarded request to `gs-{crew_id}:5476`
- **THEN** the KiroCrew SPA loads authenticated without a "Session expired" prompt

#### Scenario: WebSocket connections are proxied correctly

- **WHEN** the KiroCrew SPA opens a WebSocket connection through the dashboard port
- **THEN** the transport validates the client dashboard session and browser origin when dashboard authentication is enabled before opening the upstream connection
- **THEN** the transport proxy endpoint upgrades the connection and bidirectionally relays frames between the browser and `gs-{crew_id}:5476`
- **THEN** the upstream WebSocket handshake carries `Cookie: mc_token_5476=<crew_token>` and `Origin: http://localhost:{CREW_GATEWAY_PORT}` — the loopback origin is always in the gateway's `allowed_origins` set regardless of config
- **THEN** the gateway responds `101 Switching Protocols`

#### Scenario: Token expiry is handled transparently

- **WHEN** the stored `mc_token_5476` cookie's `session_exp` JWT claim is within 20% of `KC_GATEWAY_TOKEN_TTL` (default 24h) of expiring
- **THEN** the transport proxy endpoint re-mints the cookie before forwarding the request
- **THEN** the browser experiences no interruption
- **NOTE**: KiroCrew tokens are 2-part JWTs (`payload.signature`, not `header.payload.signature`). The `session_exp` claim (24h session lifetime) governs refresh; the `exp` claim is a short-lived one-time-URL TTL (~5 min) and SHALL NOT be used for the near-expiry check.

#### Scenario: Gateway 403 triggers cookie refresh

- **WHEN** the crew gateway returns 403 on a proxied request (e.g. after a container restart invalidates the stored cookie)
- **THEN** the transport re-mints the cookie and retries the request

#### Scenario: Dashboard live features unlock over the connected socket

- **WHEN** the KiroCrew SPA's WebSocket connects successfully (101) through the dashboard port
- **THEN** the sessions list loads, live task updates stream, and the import modal can be dismissed normally — the behaviours previously blocked by the 403

### Requirement: Caddy crew server routes to transport proxy

When registering a per-crew Caddy server via `_caddy_register_crew`, the transport SHALL configure the Caddy `reverse_proxy` to dial `ga-transport:{PORT}` and SHALL include a `rewrite` that maps the incoming request path to `/crews/{crew_id}/ui/{original_path}` before forwarding. The transport SHALL NOT inject the session cookie in the Caddy server config.

#### Scenario: Crew Caddy server upstreams the transport with a UI rewrite

- **WHEN** `_caddy_register_crew` registers a per-crew dashboard server
- **THEN** the crew `reverse_proxy` handler's upstream dial is `ga-transport:{PORT}`, not `gs-{crew_id}:5476`
- **THEN** the handler includes a `rewrite` mapping the incoming path to `/crews/{crew_id}/ui/{original_path}`
- **THEN** the handler injects no `Cookie` header — cookie injection is owned by the transport's UI-proxy endpoint

### Requirement: `ga-portal` network topology

`ga-portal` SHALL use only `ga-portside`, and crews only `ga-starboard`; portal SHALL NOT connect directly to crews. Transport bridges both networks, preserving the browser → portal → transport UI proxy → crew gateway route.

#### Scenario: ga-portal and ga-transport share ga-portside

- **WHEN** `install.sh` generates `compose.yml`
- **THEN** both `ga-portal` and `ga-transport` services declare `ga-portside` in their `networks:` block
- **THEN** `ga-portal` does NOT declare `ga-starboard`
- **THEN** no Caddy upstream in the initial config or in any `_caddy_register_crew` call dials a `gs-*` address directly — all upstreams target `ga-transport`

#### Scenario: Dashboard request still reaches crew gateway

- **WHEN** a browser requests a crew dashboard port (e.g. `https://host:64058/`)
- **THEN** `ga-portal` proxies to `ga-transport:{PORT}/crews/{crew_id}/ui/` over `ga-portside`
- **THEN** `ga-transport` proxies to `gs-{crew_id}:5476` over `ga-starboard`
- **THEN** the KiroCrew SPA loads authenticated

#### Scenario: Crew containers not reachable directly from ga-portal

- **WHEN** `ga-portal` has a misconfigured upstream targeting `gs-<crew_id>:5476`
- **THEN** the connection fails — `gs-*` are not on `ga-portside`

### Requirement: Authenticate dashboard WebSocket clients

With API-key auth enabled, transport SHALL validate the client's unexpired, unrevoked session before upstream WebSocket connection. Browser origins SHALL match trusted portal host, port, and scheme metadata; forwarded headers cannot establish origin. Reject malformed/conflicting origins without forwarding. Non-browser clients may omit Origin with a valid session. With auth disabled, preserve open access.

#### Scenario: Missing or invalid session
- **WHEN** a client on a keyed installation opens a dashboard WebSocket with no, invalid, expired, or revoked session
- **THEN** the handshake is denied and no upstream connection is made

#### Scenario: Valid same-origin browser session
- **WHEN** a client presents a valid session and the matching dashboard origin
- **THEN** the WebSocket connects and relays frames

#### Scenario: Cross-origin browser request
- **WHEN** a client presents a valid session with an untrusted, malformed, or conflicting Origin
- **THEN** the handshake is denied before the upstream connection

#### Scenario: TLS terminated before the portal
- **WHEN** dashboard TLS is terminated by an upstream proxy while Caddy TLS mode is `off` and the configured public URL uses HTTPS
- **THEN** an HTTPS Origin matching the authenticated portal host and dashboard port is accepted
- **THEN** client-supplied forwarded-scheme headers do not change the expected origin scheme

#### Scenario: Valid non-browser client
- **WHEN** a non-browser client presents a valid session without an Origin
- **THEN** it may connect through the dashboard proxy

#### Scenario: Open installation
- **WHEN** API-key authentication is disabled
- **THEN** a dashboard WebSocket may connect without a session as before
