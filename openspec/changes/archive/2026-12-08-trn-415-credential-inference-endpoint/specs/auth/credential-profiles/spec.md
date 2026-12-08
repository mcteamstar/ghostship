# Spec Delta

## MODIFIED Requirements

### Requirement: Credential profiles are stored under a named sub-namespace

Credentials SHALL be stored per profile under `DATA_DIR/credentials/<backend>/<profile>.json`
(mode 0600, directory 0700). Each envelope SHALL carry `backend`, `method`,
`stored_at`, `provider`, `payload`, and an optional `base_url` field that holds
the custom inference endpoint associated with this profile. The `base_url` field
is omitted from envelopes where no URL was supplied at login time.

#### Scenario: Profile credential is stored and loaded

- **WHEN** an operator stores a credential for a named profile
- **THEN** the envelope is written atomically and can be retrieved by backend and profile name

#### Scenario: Credential with URL is stored

- **WHEN** an operator logs in with `--url <endpoint>` for an api-key profile
- **THEN** the credential envelope includes a `base_url` field set to that endpoint

#### Scenario: Credential without URL is stored

- **WHEN** an operator logs in without `--url`
- **THEN** the credential envelope has no `base_url` field and existing behavior is unchanged

### Requirement: Status returns all profiles per backend without secret values

The `auth status` output SHALL include each stored profile's method, stored date,
and, when present, the `base_url` from the credential envelope. Secret payload
values SHALL never appear in status output.

#### Scenario: Status shows stored URL for a profile

- **WHEN** a profile credential carries a `base_url`
- **THEN** `auth status` and `GET /login/<backend>` include that URL in the profile's status entry

#### Scenario: Status omits URL when not stored

- **WHEN** a profile credential has no `base_url` field
- **THEN** status output for that profile shows no URL entry

### Requirement: HTTP POST /login/<backend>/<method> accepts a profile in the request body

The login endpoint SHALL accept an optional `url` field in the request body for
api-key login methods for Claude and Codex. When present, the value is stored in
the credential envelope as `base_url`. When absent, the envelope carries no
`base_url` and existing behavior is unchanged. Non-api-key methods SHALL reject
a supplied `url` with a 400 error.

#### Scenario: API-key login with URL stores the endpoint

- **WHEN** `POST /login/claude/api-key` or `POST /login/codex/api-key` includes a `url` field
- **THEN** the stored credential envelope includes `base_url` set to that value

#### Scenario: Non-api-key login rejects URL

- **WHEN** a hosted or OAuth login path receives a `url` field
- **THEN** the request is rejected with a 400 error
