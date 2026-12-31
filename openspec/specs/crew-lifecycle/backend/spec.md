# crew-acp-backend Specification

## Purpose

Defines how the ACP agent backend (kiro-cli vs Claude Code) is selected per crew at launch time, including configuration resolution, secret injection, and capability enforcement, so operators can run ghostship crews on different agent runtimes without code changes to the transport.

## Requirements

### Requirement: GA_CREW_ACP_BACKEND selects the agent runtime

The transport SHALL use the scalar backend default resolved from `backends.default` for new crews launched without a `backend` argument, defaulting to built-in Kiro. Kiro is always enabled; Claude and Codex are enabled by their backend sections. A crew's model settings SHALL come from its own backend. On KiroCrew 0.17.1 base images the `kiro` backend runs on the KAS engine, and the image carries no kiro-cli.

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
- **WHEN** a kiro-backend crew dispatches a task on a KiroCrew 0.17.1 base image
- **THEN** the task runs on KiroCrew's own KAS engine
- **AND** no kiro-cli is present in the image or required at any point
- **AND** the `kiro` backend name and its registry value are unchanged

### Requirement: Backend selection is recorded in the crew registry

The crew's registry entry in `crews.json` SHALL include an `acp_backend` field set to the crew's backend at launch time (`"kiro"`, `"claude"`, or `"codex"`): the `backend` argument when given, otherwise the transport default. The recorded value is the crew's backend for the rest of its life.

#### Scenario: acp_backend stored in crews.json
- **WHEN** a crew is launched with `GA_CREW_ACP_BACKEND=claude` and no `backend` argument
- **THEN** the crew's entry in `crews.json` includes `"acp_backend": "claude"`

#### Scenario: codex acp_backend stored in crews.json
- **WHEN** a crew is launched with `backend="codex"`
- **THEN** the crew's entry in `crews.json` includes `"acp_backend": "codex"`

#### Scenario: kiro backend crews omit or default the field
- **WHEN** a crew is launched on the kiro backend
- **THEN** the crew's entry in `crews.json` either omits `acp_backend` or records `"kiro"`; existing pre-TRN-167 entries without the field are treated as kiro

### Requirement: crews() response includes acp_backend

The `crews()` MCP tool response SHALL include the `acp_backend` value for each crew entry (`"kiro"`, `"claude"`, or `"codex"`), so the Admiral can see at a glance which backend each crew is using.

#### Scenario: Claude crew visible in crews()
- **WHEN** `crews()` is called and a Claude-backend crew is registered
- **THEN** the crew entry includes `"acp_backend": "claude"`

#### Scenario: Codex crew visible in crews()
- **WHEN** `crews()` is called and a Codex-backend crew is registered
- **THEN** the crew entry includes `"acp_backend": "codex"`

#### Scenario: Pre-existing crews without acp_backend field
- **WHEN** `crews()` is called and a crew entry predates TRN-167
- **THEN** the crew entry omits `acp_backend` or reports `"kiro"` as the default

### Requirement: Claude backend external network requirement

Claude crews SHALL use their resolved credential profile's inference endpoint, following the precedence in `auth/launch-profile-selection`. The transport SHALL inject the effective custom URL as `ANTHROPIC_BASE_URL` and log the effective destination at launch. When the route resolves to the native endpoint, the transport SHALL omit the custom URL and Claude Code SHALL use its default Anthropic endpoint.

#### Scenario: Base URL set — custom endpoint injected
- **WHEN** a Claude API-key profile sets a custom inference URL
- **THEN** the crew receives the profile URL and its launch warning identifies that destination

#### Scenario: Base URL unset — default Anthropic endpoint used
- **WHEN** the selected Claude profile resolves to the native route
- **THEN** the crew receives no custom Claude URL and the launch warning names `api.anthropic.com`

#### Scenario: Claude profile selects the native endpoint explicitly
- **WHEN** Claude has a backend-wide URL and the selected profile specifies a native endpoint
- **THEN** the crew uses the native Anthropic endpoint with no custom URL injected

#### Scenario: Base URL has no effect on kiro-backend crews
- **WHEN** a non-Claude crew launches on a transport with Claude routing configured
- **THEN** the transport does not inject the Claude URL into that crew

### Requirement: Codex backend external network requirement

Codex crews SHALL use their resolved credential profile's inference endpoint, following the precedence in `auth/launch-profile-selection`. The transport SHALL inject the effective custom URL as `OPENAI_BASE_URL` and log the effective destination at launch. For a custom API-key route, the transport SHALL also configure the Codex Responses provider with that URL. When the route resolves to the native endpoint, the transport SHALL omit the custom URL and leave Codex's native provider in use.

#### Scenario: Base URL set — custom endpoint injected
- **WHEN** a Codex API-key profile sets a custom inference URL
- **THEN** the crew receives the profile URL and uses it for Responses requests
- **AND** its launch warning identifies that destination

#### Scenario: Base URL unset — default OpenAI endpoint used
- **WHEN** the selected Codex profile resolves to the native route
- **THEN** the crew receives no custom Codex URL and the launch warning names `api.openai.com`

#### Scenario: Codex profile selects the native endpoint explicitly
- **WHEN** Codex has a backend-wide URL and the selected profile specifies a native endpoint
- **THEN** the crew uses the native Codex provider with no custom URL injected

#### Scenario: Base URL has no effect on non-codex crews
- **WHEN** a non-Codex crew launches on a transport with Codex routing configured
- **THEN** the transport does not inject the Codex URL into that crew

### Requirement: Codex backend requires the Codex-enabled image

The Codex adapter (`codex-acp`) is present in the spec-ops image only when `codex` is an enabled backend, so that `install.sh` passes it in `AGENT_TOOLCHAINS`. The transport SHALL NOT start with codex as the default backend unless codex is enabled, so a Codex-backend crew is never started from an image without the adapter.

#### Scenario: Codex backend on an image without the adapter
- **WHEN** `GA_CREW_ACP_BACKEND=codex` and codex is not an enabled backend
- **THEN** the transport raises a `ConfigError` at startup naming `GA_CREW_ACP_BACKEND`, `GA_AGENT_BACKENDS` and the `ghostship install` re-run as the remedy; no crew is started

### Requirement: Claude backend requires a stored credential

A Claude-backend crew SHALL require claude to hold an active credential in the credential store, of any method (`oauth`, `api-key` or `setup-token`), by the time `launch` is called. Without one, launch SHALL start the Claude authorisation-code flow (backend-credentials). The transport SHALL NOT enforce this at startup. This applies whether claude is the crew's backend by default or by the `backend` argument.

#### Scenario: No Claude credential
- **WHEN** a claude crew is launched and claude holds no credential
- **THEN** `launch` starts the Claude authorisation-code flow, returns `not_authenticated` with its `login_url`, and creates no crew container

#### Scenario: Any Claude method satisfies launch
- **WHEN** a claude crew is launched and claude's active method is `api-key`, `setup-token` or `oauth`
- **THEN** `launch` proceeds and the crew receives that credential only

#### Scenario: Missing credential does not fail at transport startup
- **WHEN** claude is enabled, holds no credential, and the transport starts
- **THEN** the transport starts successfully; the check is deferred to `launch` time

### Requirement: Codex backend requires a stored credential

A Codex-backend crew SHALL require codex to hold an active credential (`api-key` or `chatgpt`) in the credential store by the time `launch` is called. Without one, launch SHALL start the Codex ChatGPT device-code flow (backend-credentials). The transport SHALL NOT enforce this at startup. This applies whether codex is the crew's backend by default or by the `backend` argument.

#### Scenario: API key stored
- **WHEN** a codex crew is launched and codex holds an `api-key` credential
- **THEN** `launch` proceeds and the key is injected as `OPENAI_API_KEY` into the crew container

#### Scenario: ChatGPT credential stored
- **WHEN** a codex crew is launched and codex holds a `chatgpt` credential
- **THEN** `launch` proceeds and the stored `auth.json` is installed in the crew's `~/.codex/`

#### Scenario: No Codex credential
- **WHEN** a codex crew is launched and codex holds no credential
- **THEN** `launch` starts the ChatGPT device-code flow, returns `not_authenticated` with its `login_url` and `code`, and creates no crew container

#### Scenario: Missing credential does not fail at transport startup
- **WHEN** codex is enabled, holds no credential, and the transport starts
- **THEN** the transport starts successfully; the check is deferred to `launch` time

### Requirement: launch accepts a per-crew backend

`launch` SHALL accept an optional `backend` argument naming the agent runtime for the new crew, using the same backend names as configuration (today `"kiro"`, `"claude"` or `"codex"`). When it is omitted or null, the crew SHALL use the transport default backend. The value is case-insensitive.

#### Scenario: Backend omitted uses the default
- **WHEN** the default backend is `claude` and `launch(crew_id="a")` is called with no `backend`
- **THEN** the crew launches on claude, exactly as before this change

#### Scenario: Explicit backend overrides the default
- **WHEN** the default backend is `claude`, kiro holds a credential, and `launch(crew_id="a", backend="kiro")` is called
- **THEN** the crew launches on kiro and its registry entry records `"acp_backend": "kiro"`

#### Scenario: Backends coexist
- **WHEN** one crew is launched with `backend="kiro"` and another with `backend="claude"` on the same transport
- **THEN** both crews run concurrently, each on its own backend, and `crews()` reports each crew's `acp_backend`

### Requirement: Requested backend must be enabled
The backend requested from `launch` SHALL be present in the enabled backend set
derived from backend configuration sections, with Kiro always included as the
built-in backend. A missing optional backend section SHALL not be treated as enabled
merely because the backend name is supported.

#### Scenario: Absent backend request fails
- **WHEN** only `backends.claude` is configured and `launch(crew_id="a", backend="codex")` is called
- **THEN** launch SHALL return an error and create no container, volume, or registry entry

#### Scenario: Present backend request succeeds past enablement validation
- **WHEN** `backends.claude` and `backends.kiro` are configured and `launch(crew_id="a", backend="kiro")` is called
- **THEN** Kiro SHALL pass backend enablement validation and launch authentication/credential checks

#### Scenario: Disabled backend requested
- **WHEN** only `backends.claude` is configured and `launch(crew_id="a", backend="codex")` is called
- **THEN** launch SHALL return an error and create no crew

#### Scenario: Unknown backend requested
- **WHEN** `launch(crew_id="a", backend="gemini")` is called
- **THEN** launch SHALL return an error listing the enabled backends and create no crew

#### Scenario: Kiro is always launchable
- **WHEN** `backends.kiro` is absent and `launch(crew_id="a", backend="kiro")` is called
- **THEN** launch SHALL accept Kiro as the built-in enabled backend, subject to authentication

### Requirement: Launch authentication follows the crew's backend

Credential lookup, the not-authenticated login flow, and credential delivery to the new crew SHALL use the crew's backend, not the transport default. A crew SHALL receive only its own backend's credential. For the kiro backend, the not-authenticated flow is the KiroCrew KAS device-code sign-in (Builder ID, or IAM Identity Center when configured), started through the pinned-image login container.

#### Scenario: Missing credential for the requested backend
- **WHEN** the default backend is `claude` (with a claude credential stored), kiro holds no credential, and `launch(crew_id="a", backend="kiro")` is called
- **THEN** `launch` starts the kiro KAS device sign-in and returns `not_authenticated` with its `login_url`, and creates no crew container

#### Scenario: Only the crew's credential is delivered
- **WHEN** both kiro and claude hold credentials and a crew is launched with `backend="kiro"`
- **THEN** the crew receives kiro's credential (its KAS sign-in vault for a device-flow method, or `KIRO_API_KEY` for an api-key method) and none of claude's credential environment variables

### Requirement: Restarts preserve the crew's backend

Whenever the transport restarts a crew and re-applies its crew config (reconcile or recovery restart), it SHALL use the backend recorded in the crew's registry entry, treating a missing value as `kiro`. A change to the transport default SHALL NOT change the runtime of an existing crew.

#### Scenario: Default changes between launch and restart
- **WHEN** a crew was launched on kiro, the transport default is later changed to `claude`, and the crew is restarted by reconcile
- **THEN** the crew's config keeps the kiro runtime and its registry entry still records `"acp_backend": "kiro"`

#### Scenario: Claude crew restarted under a kiro default
- **WHEN** a crew was launched with `backend="claude"` while the default is `kiro`, and the crew is restarted
- **THEN** the crew's config still selects the claude runtime

### Requirement: Transport spawns name the crew's recorded backend

Every `POST /api/spawn` the transport sends to a crew gateway (single dispatch,
batch dispatch, Captain check-in, scheduled immediate dispatch, and scheduled
tick dispatch) SHALL include a `backend` field naming the
crew's recorded `acp_backend` in KiroCrew's request spelling, so the task runs on
that backend and not on one the gateway would inherit from the parent session.

#### Scenario: dispatch to a kiro crew names kiro

- **WHEN** `dispatch` sends a task to a crew whose registry entry records
  `acp_backend: "kiro"`, or records no backend
- **THEN** the `/api/spawn` body contains `"backend": "kiro"`
- **AND** never `"kas"` or another gateway-internal name.

#### Scenario: dispatch to a claude or codex crew names that backend

- **WHEN** `dispatch` sends a task to a crew recording `acp_backend: "claude"` or
  `"codex"`
- **THEN** the `/api/spawn` body names that same backend.

#### Scenario: member-slot parent does not change the runtime

- **WHEN** a dispatch is routed into a member slot
  (`parent_session="dashboard:member-<agent>"`)
- **AND** that gateway session has a different harness pick recorded
- **THEN** the task runs on the crew's recorded backend, because the body names it.

#### Scenario: batch, Captain, and scheduled dispatches name the backend

- **WHEN** batch dispatch, Captain, scheduled immediate dispatch, or a scheduled
  tick sends a spawn to a crew
- **THEN** every `/api/spawn` body names the crew's recorded backend.

#### Scenario: gateway refuses the named backend

- **WHEN** the gateway rejects the spawn because the named backend cannot start
- **THEN** `dispatch` returns an error carrying the gateway's refusal
- **AND** the transport does not resend the task without a `backend` field.

#### Scenario: in-crew nested spawns are unaffected

- **WHEN** an agent inside a crew spawns a sub-task with the `ghostship-spawn`
  helper
- **THEN** that request is not changed by this requirement, and inherits its
  parent's harness as the gateway decides.

### Requirement: Codex crews with curated model slugs receive a model catalog

When a codex crew's effective model slug matches an entry in the transport's
curated model catalog, the transport SHALL install that catalog in the crew's
Codex home at launch and set `model_catalog_json` in the managed Codex
configuration to it, so the model resolves from configured metadata instead of
codex's synthetic fallback. An entry's context window SHALL reflect the
serving configuration advertised through the crew's inference route.

#### Scenario: Curated slug receives the catalog
- **WHEN** a codex crew launches whose effective model slug has a curated
  catalog entry
- **THEN** the crew's Codex home contains the catalog file
- **AND** the managed `config.toml` sets `model_catalog_json` to it
- **AND** the model resolves without codex's "missing model metadata" synthetic
  fallback

#### Scenario: Catalog context window matches serving configuration
- **WHEN** the curated catalog entry for a slug is installed into a crew
- **THEN** its context window equals the input-token limit the crew's inference
  route advertises for that model, so codex compaction budgeting matches what
  the endpoint actually accepts

### Requirement: Catalog injection is gated on the effective model slug

The curated catalog ships with the transport and is keyed by model slug. A
codex crew whose effective model slug has no curated entry SHALL receive
exactly the configuration it receives today, with no catalog file and no
`model_catalog_json` key. Non-codex crews SHALL never receive a codex catalog.

#### Scenario: Uncurated slug is unaffected
- **WHEN** a codex crew launches whose effective model slug has no curated
  catalog entry
- **THEN** no catalog file is installed
- **AND** the managed configuration contains no `model_catalog_json` key
- **AND** launch behavior is identical to before this requirement

#### Scenario: Non-codex crews are unaffected
- **WHEN** a kiro- or claude-backend crew launches on a transport carrying the
  curated catalog
- **THEN** no codex catalog file or `model_catalog_json` key is written into
  that crew

### Requirement: Model catalog configuration is drift-protected

The transport's managed Codex configuration check SHALL treat the
`model_catalog_json` key and the installed catalog file as managed state: when
the effective managed configuration for a crew would change the catalog
pointer or the catalog content differs from what the transport would install,
the check SHALL refuse with the same class of error it already returns for a
changed provider block, and SHALL NOT silently overwrite divergent crew state.

#### Scenario: Drifted catalog pointer is refused
- **WHEN** a codex crew's existing managed configuration carries a
  `model_catalog_json` value that differs from the transport's current managed
  value
- **THEN** the drift check fails with a managed-configuration error
- **AND** the crew is not left with a half-updated Codex home

#### Scenario: Matching configuration passes
- **WHEN** a restarted or woken codex crew's managed configuration and catalog
  file match what the transport would install
- **THEN** the drift check passes and the crew continues normally
