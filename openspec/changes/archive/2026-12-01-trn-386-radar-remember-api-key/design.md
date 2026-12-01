# Design

## Context

See proposal.md for the motivation. `POST /dashboard/login` already validates the installation key and issues the HttpOnly `gs_session` cookie. Caddy uses that cookie for `forward_auth`; Radar sends it with requests. The cookie is a browser-session cookie and the server-side session store is lost on Transport restart. The standalone login page already issues a same-origin CSRF cookie, and `POST /dashboard/logout` already revokes the session and clears its cookie. Radar currently presents a manual sign-in link when an API request detects session expiry.

## Goals / Non-Goals

**Goals:**

- Reuse a valid key saved for the current origin to restore the existing server session after a browser restart or session expiry.
- Provide a visible way to forget the saved key and revoke the current session.
- Keep the HttpOnly session cookie as the credential used for protected requests.

**Non-Goals:**

- Change the session TTL, cookie attributes, Caddy's forward-auth contract, or API-key validation.
- Send the installation key with normal Radar API requests or add a token-bearing browser API.
- Make keyless/open-access installs require login.

## Decisions

### Save the key in origin-scoped local storage and use it only for login

After manual login succeeds, the login page stores the submitted key in `localStorage`. Browser storage is already scoped to the page origin, so a key saved for one site is not offered to another origin. When `/dashboard/login` loads with a saved key, its existing inline script submits that key to the existing CSRF-protected `POST /dashboard/login`, along with the fresh `gs_csrf` value and `next` value. The success response already supplies the server-validated redirect target.

The key is not added to query strings, HTML responses, Radar API calls, or telemetry. Caddy and Radar continue to authorize protected requests using the HttpOnly `gs_session` cookie. Persisting the cookie alone was considered, but it cannot establish a new session after Transport restarts and its in-memory session store is lost.

### Clear only on a definite stale-key response

The login page clears the saved key on HTTP 401, which means the current site rejected it. It retains the key on HTTP 429, network failures, or server errors and shows a retryable state; those responses do not establish that the key is stale. If local storage is blocked, the existing manual login still works without persistence.

### Re-enter the login flow after a Radar session expires

When Radar identifies a session-expired response and a saved key is available, it navigates to `/dashboard/login` with the current path, query and fragment encoded as `next`. The login page either silently restores the session and returns to that location or, after a definite 401, clears the key and presents the manual form. Without a saved key, Radar keeps its current session-expired message and sign-in link.

### Use the existing logout endpoint

Show Logout in the upper-right header when this origin has a saved key. The control removes the local key immediately and submits the existing CSRF-protected `POST /dashboard/logout`, echoing the `gs_csrf` cookie. On success, the server revokes `gs_session`, clears its cookie, and the browser returns to the login page. On failure, Radar reports that revocation was not confirmed and offers a retry; it does not claim the operator has been signed out.

An always-visible button on keyless installs was considered, but those installs have no authenticated browser session for `/dashboard/logout` to revoke. Tying the control to the saved keyed session keeps open-access Radar unchanged.

## Risks / Trade-offs

- **`localStorage` is readable by same-origin JavaScript, so an XSS could steal the installation key** → Keep the existing nonce-based CSP and standalone same-origin login page; use the saved key only in the login POST and never propagate it to Radar APIs, URLs, or logs. This reduces exposure but cannot make a persisted API key HttpOnly.
- **The key is valid for one site but may become stale after rotation** → A definite 401 clears it and returns the operator to manual login; transient errors retain it.
- **Browser storage is unavailable or disabled** → Manual login continues to work, but the browser cannot provide remembered sign-in.
- **The logout request fails after local key removal** → Keep the page in an explicit incomplete state and allow retry; do not report server-side revocation until confirmed.

## Migration Plan

No server-side data migration is needed. Existing sessions and manual login continue to work. Rollback removes the browser auto-login and header control; the existing login and logout endpoints remain compatible.
