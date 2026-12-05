# Spec Delta

## MODIFIED Requirements

### Requirement: MCP routes enforce Bearer auth and file routes enforce signed capabilities

With GA_API_KEY configured, Caddy SHALL enforce Bearer authentication for the main MCP route and for unsigned file requests. Valid signed file requests SHALL use their HMAC and expiry. Transport SHALL retain its bearer and HMAC checks.

#### Scenario: MCP request with correct token is proxied
- **WHEN** a request to `/mcp` carries `Authorization: Bearer <GA_API_KEY>` and Caddy is enabled
- **THEN** Caddy proxies it to `ga-transport:64057`

#### Scenario: MCP request without token rejected at edge
- **WHEN** a request to `/mcp` carries no or an incorrect Bearer token and `GA_API_KEY` is set
- **THEN** Caddy returns 401 with `WWW-Authenticate: Bearer`
- **THEN** the request does not reach the transport process

#### Scenario: Valid presigned file URL does not require the API key
- **WHEN** a request to `/files/*` carries a valid `sig` and `expires` query and `GA_API_KEY` is set
- **THEN** Caddy proxies the request without requiring a bearer header and the transport validates the HMAC capability

#### Scenario: Unsigned file request uses bearer protection
- **WHEN** a request to `/files/*` has no `sig` query and `GA_API_KEY` is set
- **THEN** Caddy requires the bearer token before proxying the request

#### Scenario: Invalid signed file URL is rejected by transport
- **WHEN** a request to `/files/*` carries an invalid or expired signature
- **THEN** the transport rejects the request with 403 even if the API key is unset

### Requirement: Per-crew dashboard server registration

After launch with dashboard enabled, Transport SHALL allocate a port and register the crew dashboard with a healthy Portal. The crew server SHALL use forward_auth when keyed and proxy to the configured `ga-transport:{PORT}` upstream, rewriting to `/crews/{crew_id}/ui/{path}`. The default Transport port is 64057.

#### Scenario: Crew launch registers Caddy dashboard server
- **WHEN** crew alpha launches with dashboard enabled, the default Transport port, and a healthy Portal
- **THEN** Caddy records the server as crew-alpha on the allocated port
- **AND** the upstream is ga-transport:64057 and rewrites to /crews/alpha/ui/{path}
- **AND** Transport returns the dashboard URL without starting a per-port listener

#### Scenario: Dashboard launch always succeeds when portal is healthy
- **WHEN** launch requests a dashboard and Portal is healthy
- **THEN** Transport allocates a port, registers the dashboard server and returns its URL

#### Scenario: Dashboard registration fails
- **WHEN** Portal is unavailable or dashboard registration fails during launch
- **THEN** Transport logs a warning and still returns the allocated dashboard URL
