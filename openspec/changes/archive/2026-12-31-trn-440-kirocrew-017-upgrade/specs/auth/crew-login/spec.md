# Spec Delta — auth/crew-login

## MODIFIED Requirements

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

## REMOVED Requirements

### Requirement: Kiro login prompts return bounded device details

**Reason:** The requirement exists to bound the PTY scraping of the
interactive `kiro-cli login` output (method menu, start-URL/region prompts,
profile prompt, HTTP 101 header chunking, exec-socket hangs). KiroCrew
0.17.0 removes kiro-cli from the image, and the replacement flow obtains the
verification URL and user code as structured JSON from the container
gateway's KAS login API, so the PTY behavior contract has no remaining
subject.

**Migration:** Clients keep the same response contract (`login_url`, `code`,
pending/complete polling). The menu handling, pre-filled prompt handling, and
profile-prompt keystroke are replaced by the KAS login API's provider
parameter and its `choose_profile` poll answer (the flow takes the first
offered Kiro profile). The 101-header and hung-socket bounds are replaced by
bounded HTTP timeouts on the login container calls, with the same
fail-fast-and-clean-up behavior.
