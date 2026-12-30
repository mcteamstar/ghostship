# Proposal

## Why

Ghostship runs Codex in full-access mode inside a rootless Podman crew, and the
container is the security boundary (TRN-396). KiroCrew 0.17.0 changed two text
blocks that `crews/_base/admission/patch_codex_container_boundary.py` expects:
the Codex preferred-mode docstring and the known-limitations block. The patch
fails closed, so the admission image build stops and no 0.17.0 crew can be
built. Without the patch, Codex's own bubblewrap sandbox cannot start inside the
crew (`bwrap: Can't mount devpts`), so Codex shell commands fail. Tested on a
scratch 0.17.0 image on 2026-12-29: sandbox read-only fails, sandbox off returns
the expected output.

This pylon is a prerequisite for TRN-440 (KiroCrew 0.17.0 upgrade), task 8.2.

## What Changes

- Update the patch's expected text for the two changed blocks to the 0.17.0
  wording. The replacements stay the same: Codex runs in `agent-full-access`,
  the sandbox-floor bypass stays limited to Codex with `sandbox=off`, and the
  known-limitations notice is removed.
- Keep the fail-closed behavior: if any expected block is missing or appears
  more than once, the build fails and names the patch.
- Update `tests/unit/test_codex_container_boundary_patch.py` for the new expected
  text, and add a check that the 0.17.0 text is what the patch matches.
- No change to the Codex permission resolver. Both the required and preferred
  mode values resolve to `agent-full-access` after the patch, so the 0.17.0
  `agent.codex_external_sandbox` setting has no effect in Ghostship crews.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `crew-lifecycle/configuration`: the requirement "KiroCrew Codex floor patch is
  narrow and version checked" names the expected KiroCrew text for the patch.
  The requirement's behavior does not change. Its version check covers the
  0.17.0 text.

## Impact

- `crews/_base/admission/patch_codex_container_boundary.py`: expected text for
  two blocks.
- `tests/unit/test_codex_container_boundary_patch.py`: fixtures and assertions.
- `crews/_base/admission/Containerfile`: no change expected; the COPY and RUN
  step stays.
- Dependency: TRN-440 task 8.2 (image build) and everything after it.
- Not in scope: the `INITIAL_AGENT_MODE` env var (inert; tracked by TRN-440
  task 7.2), and the Codex side-effects of 0.17.0 `read-only` mode beyond the
  patched blocks.
