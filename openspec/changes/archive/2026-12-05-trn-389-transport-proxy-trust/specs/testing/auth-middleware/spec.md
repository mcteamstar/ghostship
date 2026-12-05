# Spec Delta

## MODIFIED Requirements

### Requirement: SecurityHeadersMiddleware injects security headers on every response

The middleware SHALL add baseline security headers to every HTTP response and, when on HTTPS, a non-zero `Strict-Transport-Security` header. It SHALL detect HTTPS from the ASGI scheme or a trusted forwarded scheme. When `enforce_redirect` is enabled, plaintext HTTP requests SHALL be redirected 301 to HTTPS (control characters stripped from the redirect target).

#### Scenario: Security headers are added to responses
- **WHEN** a response passes through `SecurityHeadersMiddleware`
- **THEN** `X-Content-Type-Options: nosniff` and a Content-Security-Policy header are present in the response

#### Scenario: HSTS header added on HTTPS responses
- **WHEN** the incoming request is HTTPS (direct TLS or verified proxy metadata)
- **THEN** the response includes `Strict-Transport-Security` with a non-zero `max-age`

#### Scenario: HSTS header absent on HTTP responses
- **WHEN** the incoming request is plain HTTP
- **THEN** no `Strict-Transport-Security` header is added

#### Scenario: X-Forwarded-Proto detection
- **WHEN** a verified proxy forwards an HTTPS request over HTTP
- **THEN** the response includes HSTS and does not redirect back to HTTPS

#### Scenario: Direct plaintext request supplies a forwarded scheme
- **WHEN** an untrusted peer sends a plaintext request with a forwarded HTTPS scheme
- **THEN** the normal plaintext security rules apply

#### Scenario: Enforce-redirect sends 301 on HTTP
- **WHEN** `enforce_redirect=True` AND the request is plain HTTP AND path is not `/health`
- **THEN** a 301 redirect to the HTTPS equivalent is returned

#### Scenario: Health probe is never redirected
- **WHEN** `enforce_redirect=True` AND the request path is `/health`
- **THEN** no redirect is issued; the downstream app handles the request

#### Scenario: Control characters stripped from redirect target
- **WHEN** `enforce_redirect=True` AND the request path or host contains a control character
- **THEN** the `Location` header value has all control characters removed before the redirect is sent

#### Scenario: Headers disabled when enable_headers=False
- **WHEN** `enable_headers=False`
- **THEN** no security headers are injected and the downstream app response is forwarded unchanged

#### Scenario: Non-HTTP scope passes through unchanged
- **WHEN** a WebSocket or lifespan scope arrives
- **THEN** it is forwarded to the downstream app without any header injection or redirect

### Requirement: _request_source extracts client IP from scope or Request object
Tests SHALL verify verified proxy and socket-peer source resolution for bearer authentication and its audit path. Source resolution SHALL support both ASGI scope and Request callers and return no address if neither a verified forwarded address nor a peer is available.

#### Scenario: X-Forwarded-For first hop returned from scope dict
- **WHEN** a request from a configured trusted peer carries a valid first forwarded address
- **THEN** attribution uses the validated first forwarded address

#### Scenario: ASGI client IP returned when no XFF header
- **WHEN** a request has a peer address and has no verified forwarded address
- **THEN** scope and Request callers use the same peer fallback, including when forwarded metadata is malformed or supplied by an untrusted peer

#### Scenario: None returned when source unavailable
- **WHEN** neither trusted metadata nor a socket peer identifies the caller
- **THEN** no client address is returned
