# Proposal

## Why

Radar's API-key login currently creates a short-lived browser session, but the installation key is not remembered. A browser restart or expired session sends the operator back to the login form, and Radar has no logout control in its header.

## What Changes

- Remember a successfully submitted installation API key in browser-local storage scoped to the current origin, and use it to silently re-establish the existing session when the browser is sent to the login page.
- If the site rejects the saved key, clear it and show the login form. Keep it when an attempt fails for a network or rate-limit reason.
- Add a Logout button at the top right of Radar's header. It clears the saved key and uses the existing CSRF-protected logout endpoint to revoke and clear the server session.
- Keep the API key out of URLs, ordinary Radar API requests, logs, and analytics. Preserve open-access installs that do not configure an API key.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `transport/dashboard-login`: remember the key locally and automatically retry login when a saved key is available.
- `transport/radar-ui`: provide header logout and recover from an expired session using the saved key.

## Impact

Changes affect the standalone login page in `transport/dashboard.py`, Radar's React header and request/session handling, dashboard and frontend tests, and the Radar authentication documentation. The existing `gs_session` cookie, server-side expiry and revocation, and `/dashboard/logout` contract remain the access-control mechanism; no new endpoint or dependency is required.
