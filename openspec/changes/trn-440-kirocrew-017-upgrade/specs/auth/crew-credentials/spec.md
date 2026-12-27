# Spec Delta — auth/crew-credentials

## MODIFIED Requirements

### Requirement: Credential delivered to crews according to its method
At crew launch the transport SHALL deliver only the backend's active credential. `api-key` (kiro, claude, codex) SHALL be set as `KIRO_API_KEY`, `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` respectively. Claude `setup-token` SHALL be set as `CLAUDE_CODE_OAUTH_TOKEN`. A kiro device-flow credential SHALL be installed inside the crew as the KiroCrew gateway's KAS sign-in vault (the crew's KiroCrew data home), not as any CLI login state. Claude authorisation-code and Codex `chatgpt` credentials SHALL be installed as the CLI's login state inside the crew (for codex, `~/.codex/auth.json`).

#### Scenario: Kiro sign-in credential reaches the crew as its KAS vault
- **WHEN** kiro's active method is `builder-id` or `identity-center` and a kiro crew launches
- **THEN** the crew's KiroCrew data home holds the stored KAS sign-in vault, and `KIRO_API_KEY` is not set for that crew

#### Scenario: Exactly one Claude credential reaches the crew
- **WHEN** claude's active method is `setup-token` and a claude crew launches
- **THEN** the crew has `CLAUDE_CODE_OAUTH_TOKEN` set, and has neither `ANTHROPIC_API_KEY` nor an installed `~/.claude/` login

#### Scenario: Codex ChatGPT credential reaches the crew as login state
- **WHEN** codex's active method is `chatgpt` and a codex crew launches
- **THEN** the crew's `~/.codex/auth.json` holds the stored login and `OPENAI_API_KEY` is not set

### Requirement: Kiro auth reused across crews
The system SHALL read the stored kiro credential — the KAS vault credential
bundle for device-flow methods — and inject it into every subsequent crew's
KiroCrew data home, so a single sign-in authenticates all future crews
without repeating the device auth flow. The stored credential is a plain
file under `DATA_DIR`, mode `0600` — not a Podman secret — so reading it
never involves Podman's secret API or file-driver backing store. No
kiro-cli database exists or is read on KiroCrew 0.17.0 base images.

#### Scenario: Auth file has content
- **WHEN** `launch` creates a new kiro crew and the stored kiro credential exists with content
- **THEN** the system installs the credential into the new crew's KiroCrew data home during setup, with no login prompt shown to the caller

#### Scenario: Auth file is created or refreshed
- **WHEN** a completed device-auth flow creates or replaces the credential
- **THEN** the file is written in place with mode `0600`, flushed, for later launches to read

#### Scenario: No fallback to running crews
- **WHEN** a kiro crew is launched and kiro holds no stored credential, while other kiro crews are running and authenticated
- **THEN** the launch does not read auth from any running crew; it starts kiro's interactive login as for any unauthenticated launch
