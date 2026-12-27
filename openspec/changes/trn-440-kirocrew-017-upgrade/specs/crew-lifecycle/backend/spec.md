# Spec Delta — crew-lifecycle/backend

## MODIFIED Requirements

### Requirement: GA_CREW_ACP_BACKEND selects the agent runtime
The transport SHALL use the scalar backend default resolved from `backends.default`
for new crews launched without a `backend` argument, defaulting to built-in Kiro. Kiro is always enabled; Claude and Codex are enabled by their backend sections. The
per-backend model settings applied to a crew SHALL come from that crew's backend.
On KiroCrew 0.17.0 base images the kiro backend runs on KiroCrew's own KAS
engine: the image carries no kiro-cli, and the `"kiro"` backend name and its
registry value are unchanged — the gateway translates the kiro backend to
its KAS runtime.

#### Scenario: Scalar default selects runtime
- **WHEN** `backends.default: claude` and `backends.claude` are configured and a crew is launched without `backend`
- **THEN** the crew SHALL use Claude and record `acp_backend: "claude"`

#### Scenario: Explicit enabled backend overrides default
- **WHEN** Claude is the default, `backends.kiro` is configured, and `launch(..., backend="kiro")` is called
- **THEN** the crew SHALL use Kiro and receive Kiro's backend model settings

#### Scenario: Explicit absent backend is rejected
- **WHEN** `launch(..., backend="codex")` is called and `backends.codex` is absent
- **THEN** launch SHALL return an error naming Codex and the configured enabled backends without creating a crew

#### Scenario: Default backend is kiro
- **WHEN** `backends.default: kiro` and `backends.kiro` are configured and a crew is launched without a backend argument
- **THEN** the crew SHALL use Kiro

#### Scenario: Claude backend selected
- **WHEN** `backends.default: claude` and `backends.claude` are configured and a crew is launched without a backend argument
- **THEN** the crew SHALL use Claude

#### Scenario: Codex backend selected
- **WHEN** `backends.default: codex` and `backends.codex` are configured and a crew is launched without a backend argument
- **THEN** the crew SHALL use Codex

#### Scenario: Per-backend model settings follow the crew
- **WHEN** backend model settings differ and a crew is launched with an explicit backend
- **THEN** the crew SHALL receive the settings for its selected backend

#### Scenario: Invalid backend value is rejected at startup
- **WHEN** the scalar default names an unrecognised backend
- **THEN** startup SHALL reject the configuration rather than launching with an unknown backend

#### Scenario: Kiro backend runs on the KAS engine
- **WHEN** a kiro-backend crew dispatches a task on a KiroCrew 0.17.0 base image
- **THEN** the task runs on KiroCrew's own KAS engine
- **AND** no kiro-cli is present in the image or required at any point

### Requirement: Launch authentication follows the crew's backend

Credential lookup, the not-authenticated login flow, and credential delivery to the new crew SHALL use the crew's backend, not the transport default. A crew SHALL receive only its own backend's credential. For the kiro backend, the not-authenticated flow is the KiroCrew KAS device-code sign-in (Builder ID, or IAM Identity Center when configured), started through the pinned-image login container.

#### Scenario: Missing credential for the requested backend
- **WHEN** the default backend is `claude` (with a claude credential stored), kiro holds no credential, and `launch(crew_id="a", backend="kiro")` is called
- **THEN** `launch` starts the kiro KAS device sign-in and returns `not_authenticated` with its `login_url`, and creates no crew container

#### Scenario: Only the crew's credential is delivered
- **WHEN** both kiro and claude hold credentials and a crew is launched with `backend="kiro"`
- **THEN** the crew receives kiro's credential (its KAS sign-in vault for a device-flow method, or `KIRO_API_KEY` for an api-key method) and none of claude's credential environment variables
