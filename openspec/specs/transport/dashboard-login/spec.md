# transport/dashboard-login Specification

## Purpose

The dashboard login page is the sole user-facing HTML page served by the
transport. It SHALL present a polished, on-brand experience that matches
Ghostship's visual identity.

## Requirements

### Requirement: Dashboard login page renders HTML form
`GET /dashboard/login` SHALL serve standalone HTML with a centered 360px `#0f0f0f` card, `#7c3aed` action color and `#6d28d9` hover, and a floating ghost hero. The password field SHALL have an inline vanilla-JS visibility toggle; failed login SHALL shake the error text. Preserve `next` and `csrf_token`, async submit and redirect, and use no external CSS or JavaScript.

#### Scenario: Login page loads
- **WHEN** a browser requests `GET /dashboard/login`
- **THEN** the response is `text/html` with status 200
- **THEN** the page contains a ghost emoji hero element
- **THEN** the submit button background is `#7c3aed`

#### Scenario: Password visibility toggle
- **WHEN** the user clicks the show/hide toggle next to the API key field
- **THEN** the input type toggles between `password` and `text`

#### Scenario: Failed login shows shake animation
- **WHEN** the user submits an incorrect API key
- **THEN** the error paragraph becomes visible with a shake animation class applied
- **THEN** the shake animation plays once and does not repeat until the next failed attempt

#### Scenario: Successful login redirects
- **WHEN** the user submits the correct API key
- **THEN** the browser redirects to the server-sanitised `next` URL
- **THEN** the redirect target comes from the JSON response body, not the raw form field

#### Scenario: Unauthenticated browser is shown login page
- **WHEN** a browser hits a crew dashboard port with no session cookie
- **THEN** it lands on `/dashboard/login?next=<original-url>`
- **THEN** the response is a valid HTML page with a password form

### Requirement: Dashboard login uses a per-page CSRF cookie and form field

Each login page response SHALL issue a fresh random `gs_csrf` cookie with `SameSite=Strict` and `Secure` when TLS is active. The page SHALL echo that cookie in the `csrf_token` form field. The login handler SHALL compare the non-empty cookie and field in constant time and reject missing or mismatched values with HTTP 403 before evaluating the API key.

#### Scenario: Two login page responses issue distinct nonces
- **WHEN** the dashboard login page is rendered twice
- **THEN** the responses issue different `gs_csrf` values, including after an earlier session expires
- **AND** the form echoes the browser's current cookie value

#### Scenario: Missing or forged login CSRF value
- **WHEN** the login form cookie or field is missing or the values differ
- **THEN** the response is HTTP 403 without checking the API key or issuing a session

#### Scenario: Matching login CSRF values
- **WHEN** the cookie and form field match and the API key is valid
- **THEN** login returns HTTP 200 and issues a `gs_session` cookie

### Requirement: Dashboard login remembers the API key for this browser origin
After a successful keyed login, the browser SHALL save the installation API key locally for the current origin and use it only to restore a Portal session through `POST /dashboard/login`. It SHALL NOT send the saved key in URLs, ordinary Radar API requests, logs, or analytics.

#### Scenario: Successful manual sign-in is remembered
- **WHEN** an operator signs in with a valid API key
- **THEN** the browser stores that key for the current origin and continues using the existing `gs_session` cookie for protected requests

#### Scenario: A saved key restores an expired session
- **WHEN** the browser loads `/dashboard/login` with a saved key for that origin
- **THEN** it submits the key through the existing CSRF-protected login flow and, on success, redirects to the server-validated `next` URL without asking the operator to re-enter the key

#### Scenario: Browser storage is unavailable
- **WHEN** the browser cannot read or write local storage
- **THEN** manual login remains usable and the page does not claim the key was remembered

### Requirement: A rejected saved API key is cleared
When the current site's login endpoint rejects a saved key as invalid, the browser SHALL remove that key and present the login form. A failure that does not establish that the key is invalid SHALL retain it.

#### Scenario: Site rejects a stale saved key
- **WHEN** automatic login with a saved key returns HTTP 401
- **THEN** the browser clears the saved key and asks the operator to sign in again

#### Scenario: Login is throttled or unavailable
- **WHEN** automatic login returns HTTP 429 or fails because of a network or server error
- **THEN** the browser keeps the saved key and presents a retryable login state
