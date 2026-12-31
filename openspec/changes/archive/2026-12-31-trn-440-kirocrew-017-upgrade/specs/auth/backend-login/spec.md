# Spec Delta — auth/backend-login

## MODIFIED Requirements

### Requirement: First-time device auth flow
The system SHALL initiate a KiroCrew KAS device-code sign-in through the
pinned-image login container's gateway KAS login API when the kiro profile
holds no stored credential, and return a login URL (and code, if available)
instead of finishing crew setup. The stored kiro credential for a
device-flow method is the completed sign-in's KAS vault credential bundle;
no kiro-cli auth rows exist or are read.

#### Scenario: No auth file exists
- **WHEN** `launch` is called for a kiro crew and no kiro credential is stored for its profile (no legacy `ga-kiro-auth` file exists or is read on a KiroCrew 0.17.1 base image)
- **THEN** the system starts the KAS device-code sign-in through a `ga-login-<token>` container running the pinned image, registers the crew with status `auth_required` and the returned login URL, and returns that status to the caller without minting a cookie

#### Scenario: Resuming after auth
- **WHEN** `launch` is called again with the same `crew_id` whose registry status is `auth_required`
- **THEN** the system checks the pending flow's completion; if the sign-in completed, it stores the KAS vault credential bundle, proceeds to finish crew setup; if not, it returns the same `auth_required` status and login URL again

### Requirement: Kiro auth state transitions
The transport SHALL track kiro auth as unauthenticated, pending or authenticated, from whether kiro holds an active credential. `POST /login/kiro/builder-id` or `POST /login/kiro/identity-center` moves to pending; `GET /login/kiro` completing moves to authenticated; `POST /login/kiro/api-key` moves to authenticated; `POST /logout/kiro` moves to unauthenticated from either state, cancelling any pending flow. The transport SHALL NOT make any other transition.

#### Scenario: Device login allowed when already authenticated
- **WHEN** a kiro device login is started and kiro already holds a credential
- **THEN** the flow starts, and the existing credential is replaced only when the flow completes

#### Scenario: Cannot login when login already in progress
- **WHEN** a kiro device login is started while a kiro flow is already pending
- **THEN** the transport returns HTTP 409 with a message indicating a login is already in progress and `GET /login/kiro` should be polled

#### Scenario: Auth injected into running kiro crews on login completion
- **WHEN** `GET /login/kiro` first returns `status: "complete"`
- **THEN** the transport has stored kiro's KAS vault credential bundle with mode `0600` and has injected it into every running crew whose registry status is `running`, whose `acp_backend` is `kiro` (an absent `acp_backend` counts as kiro), and whose `acp_profile` matches the completed flow's profile, without restarting those crews; running claude and codex crews are not modified

#### Scenario: Orphaned temp containers cleaned up on startup
- **WHEN** the transport starts and one or more containers named `ga-login-*` exist
- **THEN** those containers are stopped and removed during `_reconcile_registry` before any other operations

#### Scenario: Logout leaves running crews untouched
- **WHEN** `POST /logout/kiro` is called while kiro holds a device-flow credential and kiro crews are running
- **THEN** the stored credential is deleted, and no running crew's KiroCrew data home or KAS vault is modified

#### Scenario: Logout from pending
- **WHEN** a kiro device login is pending and `POST /logout/kiro` is called
- **THEN** the flow is cancelled through the login container's KAS login API, its login container removed, and kiro auth is unauthenticated

### Requirement: Kiro login method selects the identity provider
`identity-center` SHALL start a KiroCrew KAS device sign-in with provider
`idc`, using the start URL and region from the request, or else the
configured `KIRO_IDENTITY_PROVIDER` and `KIRO_REGION`. `builder-id` SHALL
start provider `builder_id`. The provider mapping SHALL be derived from the
method and SHALL NOT be configurable. A kiro `api-key` credential SHALL skip
the device flow. Claude and Codex crews SHALL receive no kiro auth.

#### Scenario: Identity Center flow
- **WHEN** `POST /login/kiro/identity-center` is called with a start URL and a region
- **THEN** the KAS device sign-in is started with provider `idc`, that start URL, and that region

#### Scenario: Identity Center from configuration
- **WHEN** `POST /login/kiro/identity-center` is called with no start URL or region and `KIRO_IDENTITY_PROVIDER` and `KIRO_REGION` are configured
- **THEN** the Identity Center flow runs with the configured values

#### Scenario: Identity Center flow missing inputs
- **WHEN** `POST /login/kiro/identity-center` is called with no start URL or region and none configured
- **THEN** the transport returns HTTP 400 naming the missing input and starts no container

#### Scenario: Builder ID flow
- **WHEN** `POST /login/kiro/builder-id` is called
- **THEN** the KAS device sign-in is started with provider `builder_id` and completes with a device code and verification URL from the gateway's KAS login API — no login-method menu or prompt scraping is involved

#### Scenario: Kiro API key — device flow skipped
- **WHEN** kiro's active method is `api-key` and `launch` is called for a kiro crew
- **THEN** the system does NOT start a device flow and does NOT inject any KAS vault credential into the crew
- **THEN** the stored key is passed as `KIRO_API_KEY` to the crew container at creation time
- **AND** the crew config sets `agent.kas_api_key_first` true, so the injected key is preferred over any sign-in stored in the crew home

#### Scenario: Kiro device credential — unchanged injection
- **WHEN** kiro's active method is a device-code method and a kiro crew is launched
- **THEN** the stored KAS vault credential bundle is installed into the crew's KiroCrew data home as its KAS sign-in

#### Scenario: Claude or Codex backend — no kiro auth state required
- **WHEN** a claude or codex crew is launched and kiro holds no credential
- **THEN** `launch` proceeds without requiring kiro auth state
