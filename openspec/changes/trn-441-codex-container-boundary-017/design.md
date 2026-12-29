# Design

## Context

The TRN-396 patch lets KiroCrew run Codex in `agent-full-access` mode inside the
rootless Podman crew. The patch rewrites KiroCrew's Python source in the
admission image, and it fails closed when expected text is missing.

Checked against the KiroCrew 0.17.0 image on 2026-12-29
(`/usr/lib/python3.12/site-packages/kiro_crew/agent_sdk/`):

| Expected block | Match count on 0.17.0 |
|:---|:---|
| sandbox floor (`tool_gate.py`) | 1 |
| permission doc (`backends_routing.py`) | 1 |
| required permission (`backends_routing.py`) | 1 |
| preferred-mode doc (`backends_routing.py`) | 0, text rewrapped |
| preferred permission (`backends_routing.py`) | 1 |
| known-limitations block (`backends_routing.py`) | 0, notice text changed |

A proposed port with the two changed blocks replaced by their 0.17.0 text was
applied to copies outside the repo. Both patched files compile. The effect on
runtime behavior is not tested yet.

## Goals / Non-Goals

**Goals:**
- Patch the 0.17.0 image with the same behavior TRN-396 has on 0.16.x.
- Keep the fail-closed check and the narrow sandbox-floor bypass.

**Non-Goals:**
- Changing which Codex mode is used. The mode stays `agent-full-access`.
- Using `agent.codex_external_sandbox`. No codex-acp release offers the
  external-sandbox mode yet (agentclientprotocol/codex-acp#732).
- Rewriting the patch to be version-independent. The fail-closed design stays.

## Decisions

### D1. Update expected text to the 0.17.0 blocks, keep replacements unchanged

The two changed blocks have one expected text each in the 0.17.0 source. The
replacement text stays the same, so the behavior is the same as on 0.16.x. The
expected text is copied from the pinned 0.17.0 source, not typed by hand.

Alternative: drop the two documentation and limitation replacements, and keep
only the code replacements. Rejected for now: the known-limitations block would
then keep a notice that says Codex is in `read-only` mode, which is wrong for a
Ghostship crew. Dropping the block with `KNOWN_LIMITATIONS = ()` keeps the
notice out of Ghostship crews, as 0.16.x did.

### D2. Keep the fail-closed check

Each expected block must match exactly once. Any mismatch raises and the build
stops. This is the behavior the existing unit test and the main spec require.

### D3. No change to the permission resolver

On 0.17.0, `permission_value_for` returns the required value unless the
preferred value is offered, and the external-sandbox path needs
`agent.codex_external_sandbox`. The patch sets both values to
`agent-full-access`, so the resolver returns that value in either case.

## Risks / Trade-offs

- [Behavior on 0.17.0 is inferred from the source and one CLI test] → Verify
  with a Codex chat through a built crew (tasks section 3).
- [Upstream changes the text again] → The fail-closed check catches it at build
  time, as designed.

## Open Questions

None that change the build. The Codex chat check in tasks section 3 needs an
OpenAI key or the carrier supply profile. That is a human input.
