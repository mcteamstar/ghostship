# Tasks

## 1. Update the patch for KiroCrew 0.17.0

- [x] 1.1 Copy the 0.17.0 text of the preferred-mode documentation block and the known-limitations block from `kiro_crew/agent_sdk/backends_routing.py` in the pinned image. Write them into `patch_codex_container_boundary.py` as the expected text, exactly. Verification: each expected block matches the 0.17.0 source exactly once (check with a script that reads the source out of the image).
- [x] 1.2 Keep the replacements unchanged. Verification: `git diff` shows changes only to the expected-text constants.
- [x] 1.3 Confirm the patch still fails closed: run it against a copy of the 0.17.0 source with one expected block altered, and check that it raises before writing. Verification: the run raises and the file is unchanged.

## 2. Tests

- [x] 2.1 Update `tests/unit/test_codex_container_boundary_patch.py` for the new expected text. Verification: `pytest tests/unit/test_codex_container_boundary_patch.py` passes.
- [x] 2.2 Add a test that the patch applies to the 0.17.0 source text, with fixtures copied from the pinned image. Verification: the test passes and fails if one fixture block is changed.
- [x] 2.3 Run the full unit suite. Verification: `pytest tests/unit -q` passes.

## 3. Crew verification (needs human input)

- [x] 3.1 Build the admission and spec-ops images with the patch on a host with rootless Podman. Verification: both images build. Needs a build host (same host requirement as TRN-440 task 8.2).
- [x] 3.2 Run one Codex chat in a crew built from the image, with a shell command. Verification: the command runs and reports its output, through Crew's gate. Needs a Codex login: the operator has one on the Mac, and the carrier supply profile also works.
