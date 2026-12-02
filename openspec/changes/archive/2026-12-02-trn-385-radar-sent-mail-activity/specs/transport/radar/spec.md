# Spec Delta

## ADDED Requirements

### Requirement: Radar proxies the fleet mail activity summary
Radar SHALL expose a browser-facing fleet mail activity endpoint and proxy it to Transport with the shared secret. The endpoint SHALL return aggregate counts and time buckets only, without message content or identifiers.

#### Scenario: Authenticated browser requests activity
- **WHEN** a browser requests `GET /api/crews/mail-activity` through the existing Portal session gate
- **THEN** Radar calls `GET /internal/crews/mail-activity` with `X-Transport-Token`
- **AND** Radar returns the Transport activity summary to the browser

#### Scenario: Transport cannot provide activity
- **WHEN** Transport is unreachable or returns an error for the activity request
- **THEN** Radar returns a safe unavailable response and does not present a partial or empty summary as successful data

#### Scenario: Activity route remains private to Portal sessions
- **WHEN** an unauthenticated browser requests `GET /api/crews/mail-activity` on a keyed install
- **THEN** the existing Caddy session gate prevents the request from reaching Radar
