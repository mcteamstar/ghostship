# Spec Delta — crew-lifecycle/configuration

## MODIFIED Requirements

### Requirement: KiroCrew Codex floor patch is narrow and version checked

The shared admission image SHALL apply a version-checked KiroCrew patch that sets the Codex ACP `mode` to `agent-full-access` and bypasses its sandbox-floor refusal only when the effective sandbox mode is explicitly `off`. Other harnesses and sandbox modes SHALL retain the upstream guard. The patch SHALL match the expected KiroCrew text for the Codex sandbox floor, the Codex permission mode, the Codex preferred permission mode, the Codex preferred-mode documentation, and the known-limitations block of the KiroCrew release pinned in the admission image. Each expected block SHALL match exactly once.

#### Scenario: Upstream Codex floor changes
- **WHEN** the pinned KiroCrew source no longer matches the expected permission mode or sandbox-floor code
- **THEN** the admission image build fails and names the patch that requires review.

#### Scenario: Upstream Codex documentation or limitation text changes
- **WHEN** the pinned KiroCrew source no longer matches the expected preferred-mode documentation or known-limitations block
- **THEN** the admission image build fails and names the patch that requires review
- **AND** the patch does not write a partial replacement.

#### Scenario: Codex shell runs inside the crew container on KiroCrew 0.17.0
- **WHEN** a Codex crew is built from the KiroCrew 0.17.0 base image with the patch applied
- **THEN** the Codex ACP `mode` resolves to `agent-full-access` for both the required and the preferred value
- **AND** a Codex shell command executes without Codex's nested bubblewrap sandbox.
