# Tasks

## 1. Remember and restore the dashboard login

- [ ] 1.1 Update the standalone login page to save a key only after successful manual login and silently submit an origin-local saved key through the existing CSRF-protected login flow; verify success, safe `next` redirects, and storage-unavailable behavior with focused login tests.
- [ ] 1.2 Handle login outcomes so only HTTP 401 clears a saved key, while rate limits, network failures, and server errors retain it and offer retry; verify each outcome with focused login tests.
- [ ] 1.3 Update `docs/radar.md` to explain remembered sign-in, browser-local key storage, and the existing manual-login fallback; verify the documented flow matches the login page behavior.

## 2. Restore expired sessions and add logout

- [ ] 2.1 When Radar detects an expired session, redirect to the login page with the current path, query, and fragment as `next` if a saved key exists; otherwise retain the sign-in message and link. Verify both paths and that restoration does not create a redirect loop with focused Radar tests.
- [ ] 2.2 Add a top-right Logout control when a saved key exists; clear the saved key and call the existing CSRF-protected logout endpoint, returning to login on success and showing a retryable, unconfirmed-revocation state on failure. Verify success, failure, retry, and keyless-install behavior with focused UI tests.
- [ ] 2.3 Update `docs/radar.md` with the Logout behavior and verify its description matches the implemented success and failure states.

## 3. Integration verification

- [ ] 3.1 Run the relevant dashboard and Radar test suites together and verify remembered login, stale-key recovery, protected requests using only the HttpOnly session cookie, logout, and open-access behavior work as one flow.
