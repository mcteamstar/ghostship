# Spec Delta

## ADDED Requirements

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
