# Spec Delta

## ADDED Requirements

### Requirement: Radar offers a header logout action
When a remembered API key exists for the current origin, Radar SHALL show an accessible Logout button at the top right of the header. Successful logout SHALL clear the local key, revoke the current `gs_session` through the existing CSRF-protected endpoint, and navigate to the login page.

#### Scenario: Operator logs out
- **WHEN** an operator selects Logout and the logout request succeeds
- **THEN** Radar removes the saved key, the server revokes and clears the session cookie, and the browser returns to the login page

#### Scenario: Open-access install has no remembered key
- **WHEN** Radar is used on an install that has no saved key for the current origin
- **THEN** the header does not offer a logout action that cannot log out an authenticated session

#### Scenario: Logout request fails
- **WHEN** the server cannot confirm logout
- **THEN** Radar has already removed the saved key, reports that session revocation did not complete, and offers a retry instead of claiming the session was revoked

## MODIFIED Requirements

### Requirement: Expired session is reported clearly
Radar SHALL detect that a request was redirected to the login page or answered with an HTML page instead of data. If a saved API key exists for the current origin, Radar SHALL navigate to the same-origin login flow while preserving the current location so the key can restore the session. Without a saved key, Radar SHALL show a "Session expired, sign in again" state with a link to the login page. It SHALL NOT show a JSON parse error. A response that is empty or has another non-JSON, non-HTML body SHALL be an ordinary request failure, not a session expiry.

#### Scenario: Poll after session expiry
- **WHEN** a fleet poll is redirected to `/dashboard/login` and no saved key exists
- **THEN** Radar shows "Session expired, sign in again" with a sign-in link and stops showing parse errors

#### Scenario: Poll after session expiry with a saved key
- **WHEN** a fleet poll is redirected to `/dashboard/login` and a saved key exists
- **THEN** Radar opens the login flow with the current location preserved so a valid key can restore the session and return to the page

#### Scenario: Poll after session expiry without a saved key
- **WHEN** a fleet poll is redirected to `/dashboard/login` and no saved key exists
- **THEN** Radar shows "Session expired, sign in again" with a sign-in link and stops showing parse errors

#### Scenario: Detail fetch after session expiry
- **WHEN** a crew detail request is redirected to the login page and no saved key exists
- **THEN** the detail shows the same session-expired state

#### Scenario: Login page served as a 200
- **WHEN** a request is answered with HTTP 200 and an HTML body
- **THEN** Radar handles it as session expiry and follows the saved-key or manual-login path

#### Scenario: Empty 200 is not a session expiry
- **WHEN** a request is answered with HTTP 200, no content type and an empty body
- **THEN** Radar treats it as a failed request for that section and does not show "Session expired, sign in again"
