# Crew Login Specification

## Purpose

Exposes operator-facing HTTP endpoints on the transport server for authenticating and de-authenticating the Ghost Academy via kiro-cli device flow. The operator never needs to SSH into a container or name a specific crew — login spins up its own ephemeral container, extracts the auth rows on completion, propagates them to all running crews, then tears itself down.

## Requirements

### Requirement: Abandoned kiro login flows expire without polling

An in-progress kiro login flow (`_login_pending` is non-None) that has not completed within 900 seconds of starting SHALL be expired by a periodic maintenance sweep, independent of whether `GET /login` is polled. On expiry the transport SHALL stop and remove the associated `ga-login-<token>` container (best-effort) and clear `_login_pending`.

#### Scenario: Abandoned kiro flow is expired by the maintenance sweep
- **GIVEN** a kiro login flow has been pending for more than 900 seconds
- **WHEN** the periodic maintenance sweep runs
- **THEN** the `ga-login-<token>` container is stopped and removed and `_login_pending` is set to None — a subsequent `POST /login` is accepted

#### Scenario: Active kiro flow is not expired prematurely
- **GIVEN** a kiro login flow started less than 900 seconds ago
- **WHEN** the periodic maintenance sweep runs
- **THEN** `_login_pending` is unchanged and the container is not removed

### Requirement: GET /login propagates completed authentication

The route SHALL inspect the temporary container's KiroCrew (KAS) sign-in
state through the container gateway's KAS login API; on completion, it SHALL
store the completed sign-in's KAS vault credential bundle as the kiro
profile's stored credential, inject it into running kiro crews, and remove
the temporary container.

#### Scenario: No login in progress
- **WHEN** `GET /login` is called and `_login_pending` is None
- **THEN** the response returns HTTP 404

#### Scenario: Auth still in progress
- **WHEN** `GET /login` is called and the temporary container's KAS login poll reports the device sign-in as still pending (or awaiting a Kiro profile choice that the flow is resolving)
- **THEN** the response returns `status: "pending"`

#### Scenario: Auth completed
- **WHEN** `GET /login` is called and the temporary container's KAS login poll reports the sign-in as authorized
- **THEN** the transport stores the KAS vault credential bundle for the flow's profile with mode `0600`, injects it into all running kiro crews, nukes the temp container, clears `_login_pending` only if its container name matches, and the response returns `status: "complete"`

### Requirement: GET /login clears only its own pending flow

When clearing `_login_pending`, the handler SHALL verify the pending container name still matches the container it completed; otherwise it SHALL leave the newer flow intact.

#### Scenario: Concurrent login started between nuke and clear
- **WHEN** `GET /login` completes a login flow but a new `POST /login` has set `_login_pending` to a different container between nuke and the clear attempt
- **THEN** the handler does NOT clear `_login_pending` and the new login flow proceeds undisturbed
### Requirement: Admiral mail signature verification is reliable

The `verify-admiral-sig` script SHALL construct the verification payload using the
canonical length-prefixed encoding defined in `admiral-sig/payload-format`. It SHALL NOT
strip, normalize, or otherwise modify the body before payload construction. It SHALL
exit 1 cleanly when the message is multipart (i.e., `get_payload()` returns a non-string
value) rather than raising an unhandled exception.

#### Scenario: Captain order with valid signature is accepted

- **WHEN** Raven reads a captain mailbox message sent by the transport via `_format_captain_mail`
- **THEN** `verify-admiral-sig` exits 0 and Raven treats the message as a genuine Admiral
  standing order

#### Scenario: Captain order with invalid signature is rejected

- **WHEN** a message in the captain mailbox has a forged or missing `X-Admiral-Sig` header
- **THEN** `verify-admiral-sig` exits 1 and Raven does not act on it

#### Scenario: Multipart message is rejected cleanly

- **WHEN** `verify-admiral-sig` processes a MIME multipart message
- **THEN** it exits 1 without raising an unhandled exception

### Requirement: POST /login/kiro starts a dedicated device flow

The transport SHALL expose Builder ID and Identity Center routes in place of `POST /login`. Each SHALL start an unregistered `ga-login-<token>` container from the pinned KiroCrew image and begin a KAS device sign-in through its gateway. The response SHALL carry the verification URL and user code. A failing step SHALL remove the container and clear the pending flow, and every container call SHALL be time-bounded.

#### Scenario: Login initiated successfully
- **WHEN** `POST /login/kiro/builder-id` is called with no pending flow
- **THEN** a `ga-login-<token>` container is started, `_login_pending` is set to a non-None sentinel before the lock is released, the KAS device sign-in is started with provider `builder_id` through the container gateway as its owner, the response includes `status: "pending"`, `login_url`, and `code` taken from the KAS login API's verification URL and user code, and the flow's poll continues in the background

#### Scenario: Identity Center sign-in carries its provider settings
- **WHEN** `POST /login/kiro/identity-center` is called with a start URL and region
- **THEN** the KAS device sign-in is started with provider `idc` and those values, and the response carries the verification URL and user code

#### Scenario: Auth service unreachable at start
- **WHEN** `POST /login/kiro/builder-id` is called and the login container's KAS login API reports the Kiro auth service is unreachable or fails the start
- **THEN** the temp container is removed, `_login_pending` is cleared, and the response reports the failure so the operator can retry

#### Scenario: Login routes stay out of the MCP tool list
- **WHEN** the MCP tool list is read
- **THEN** the Builder ID and Identity Center login routes are not listed

#### Scenario: Sign-in uses only the gateway's structured answers
- **WHEN** a Kiro sign-in runs in its login container
- **THEN** the verification URL and user code come from the gateway's structured response, and no kiro-cli prompt is parsed

#### Scenario: API-key authentication applies
- **WHEN** `GA_API_KEY` is configured and `POST /login/kiro/builder-id` is called without a valid bearer token
- **THEN** the transport responds with `401 Unauthorized`

### Requirement: Kiro login permits credential replacement and serializes flows

An existing credential SHALL NOT block login. A pending flow SHALL return 409 to another request, concurrent POSTs SHALL serialize, and launch SHALL start a flow only when none is pending.

#### Scenario: Already authenticated
- **WHEN** `POST /login/kiro/builder-id` is called and kiro already holds a credential
- **THEN** the flow starts as normal, and the existing credential remains active until the new flow completes

#### Scenario: Login already in progress
- **WHEN** `POST /login/kiro/builder-id` is called while a login flow is pending
- **THEN** the response returns HTTP 409 with a message indicating a login is already in progress and `GET /login/kiro` should be polled

#### Scenario: Concurrent POST /login requests are serialised
- **WHEN** two `POST /login/kiro/builder-id` requests arrive simultaneously with no pending flow
- **THEN** exactly one request proceeds and starts a container; the other observes the sentinel and returns HTTP 409

#### Scenario: Login flow initiated from within launch (no existing pending flow)
- **WHEN** `launch` is called without valid auth, no login flow is currently pending, and `_initiate_login()` is called internally
- **THEN** a `ga-login-<token>` container is started, `_login_pending` is set to a non-None sentinel before the lock is released (same TOCTOU guard as a direct `POST /login/kiro/builder-id` call), and `login_url` and `code` are extracted and returned to the caller via the `launch` error response — the background drain thread continues running to completion

#### Scenario: Login flow initiated from within launch (flow already pending)
- **WHEN** `launch` is called without valid auth and a login flow is already in progress (the `_login_pending` sentinel is set)
- **THEN** `launch` does NOT start a second container; the response includes `error: "not_authenticated"` and `login_pending: true` so the caller knows to poll `GET /login/kiro`
