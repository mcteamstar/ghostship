## REMOVED Requirements

### Requirement: Codex sessions require verified read-only ACP mode

#### Scenario: Codex session refused when not read-only
- **WHEN** a Codex-backend crew's `session/new` does not advertise `mode=read-only`
- **THEN** the ACP tool gate refuses the session before the first prompt rather than proceeding with an unverified mode

## MODIFIED Requirements

### Requirement: Codex governance model is documented

The spec and `docs/architecture.md` SHALL state that Codex ACP runs in `agent-full-access` mode with KiroCrew sandboxing disabled, using the rootless Podman crew container as its OS execution boundary. KiroCrew's per-command approval and policy route does not constrain Codex in this mode. The Codex process can read credentials in its crew home. Podman's container restrictions remain in force.

#### Scenario: Governance model documented in architecture docs
- **WHEN** an operator reads `docs/architecture.md`
- **THEN** they find a note explaining that Codex's own command sandbox and KiroCrew's process and policy gates do not constrain Codex, crew-home credentials are accessible to that crew, and the crew continues to run under the Podman container restrictions.

## ADDED Requirements

### Requirement: Codex commands use full ACP access

Codex ACP sessions SHALL start with `INITIAL_AGENT_MODE=agent-full-access`, and KiroCrew's Codex `mode` option SHALL be set to `agent-full-access`, so Codex's command runner does not create a nested bubblewrap sandbox or ask for command approval.

#### Scenario: Codex shell command executes without a nested Codex sandbox
- **WHEN** a Codex-backed task runs a shell command on rootless Podman
- **THEN** Codex does not attempt its own bubblewrap namespace
- **AND** Codex does not ask for approval before running the command.

### Requirement: Codex commands use the rootless container boundary

KiroCrew SHALL use `agent.sandbox=off` and `agent.sandbox_allow_unsandboxed_exec=true` for Codex. The image patch SHALL bypass KiroCrew's sandbox-floor refusal only for Codex when the effective sandbox mode is `off`. Codex commands SHALL run within the existing rootless Podman container restrictions and SHALL have access to credentials in their crew home.

#### Scenario: Codex uses the rootless crew container
- **WHEN** a Codex-backed task runs in a crew
- **THEN** commands run under the Podman container's existing mounts, rootless identity, seccomp, and capability restrictions
- **AND** the Codex process can read credentials stored in its crew home.
