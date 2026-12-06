# Spec Delta

## MODIFIED Requirements

### Requirement: Crew config patches sandbox=off for Podman rootless compatibility

Ghostship SHALL configure Kiro and Claude crews with `agent.sandbox: off` and `agent.sandbox_allow_unsandboxed_exec: true` for rootless Podman compatibility. The Podman container remains the outer OS isolation boundary. Codex crews SHALL use the Codex-specific settings below.

#### Scenario: Crew spawns succeed on Podman rootless
- **WHEN** Ghostship generates the crew config for Kiro or Claude on rootless Podman
- **THEN** the `agent` block contains `sandbox: off` and `sandbox_allow_unsandboxed_exec: true`

#### Scenario: Crew spawns succeed on Podman rootless with 0.6.0 image
- **WHEN** a Kiro crew uses `ghcr.io/kirodotdev/kirocrew:0.6.0` on rootless Podman
- **THEN** the `agent` block sets `sandbox: off` and dispatch does not need the inner namespace mounts

#### Scenario: sandbox=off does not affect authentication or governance
- **WHEN** Ghostship configures a Kiro crew with `sandbox: off`
- **THEN** Kiro CLI authentication, model selection and the applicable gateway governance policy remain in effect

## ADDED Requirements

### Requirement: Codex requires the inner agent sandbox

Ghostship SHALL configure Codex crews with `agent.sandbox: auto` and `agent.sandbox_allow_unsandboxed_exec: false` so their permission route uses KiroCrew's OS credential mask.

#### Scenario: Codex crew configuration is generated
- **WHEN** Ghostship applies its crew configuration for the Codex backend
- **THEN** the effective `agent` configuration selects `sandbox: auto` and rejects fallback to execution without the inner sandbox
