## ADDED Requirements

### Requirement: Codex ACP skips its nested command sandbox

Ghostship SHALL set `INITIAL_AGENT_MODE=agent-full-access` in Codex crew containers so Codex CLI does not create a nested bubblewrap namespace inside rootless Podman.

#### Scenario: Codex ACP starts without a nested shell sandbox
- **WHEN** Ghostship launches a Codex-backed crew
- **THEN** its container environment contains `INITIAL_AGENT_MODE=agent-full-access`
- **AND** Codex does not attempt a nested bubblewrap namespace inside rootless Podman.

### Requirement: Codex uses the rootless crew container as its OS boundary

Ghostship SHALL configure Codex crews with KiroCrew `agent.sandbox: off` and `agent.sandbox_allow_unsandboxed_exec: true`. The rootless Podman crew container is their OS execution boundary, and Codex can read credentials stored in its crew home.

#### Scenario: Codex crew configuration selects the container boundary
- **WHEN** Ghostship applies its crew configuration for the Codex backend
- **THEN** the effective `agent` block contains `acp_backend: codex`, `sandbox: off`, and `sandbox_allow_unsandboxed_exec: true`

#### Scenario: Codex command executes inside the rootless crew container
- **WHEN** a Codex-backed task runs a shell command in a rootless Podman crew
- **THEN** the command runs within the existing Podman container restrictions
- **AND** the Codex process can read credentials stored in its crew home.

### Requirement: KiroCrew Codex floor patch is narrow and version checked

The shared admission image SHALL apply a version-checked KiroCrew patch that sets the Codex ACP `mode` to `agent-full-access` and bypasses its sandbox-floor refusal only when the effective sandbox mode is explicitly `off`. Other harnesses and sandbox modes SHALL retain the upstream guard.

#### Scenario: Upstream Codex floor changes
- **WHEN** the pinned KiroCrew source no longer matches the expected permission mode or sandbox-floor code
- **THEN** the admission image build fails and names the patch that requires review.
