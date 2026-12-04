# Tasks

## 1. Image compatibility and sandbox isolation

- [x] 1.1 Extend the `spec-ops` compatibility patch to seal the verified scratch mask by descriptor. Build the image and verify `tests/unit/test_sandbox_seal_patch.py` detects missing and duplicate upstream blocks and replaces both expected seal blocks.
- [x] 1.2 Verify the effective Codex sandbox settings and required seal behavior. Run the focused lifecycle tests and `tests/integration/test_codex_sandbox.py` in a disposable rootless Podman container with SELinux enforcing. Confirm the assigned scratch writes persist, sibling scratch and the signing key stay hidden, and either simulated seal failure stops startup.

## 2. Corsair deployment and smoke test

- [x] 2.1 Install the rebuilt image on Corsair and verify transport health. Launch a fresh Codex crew, dispatch the fixture copy, and confirm `CODEX_SMOKE_OK` and a byte-for-byte match on the retrieved output. Record the results in the design.

## Workflow follow-up

- Assimilate the validated delta into the main specs when the change is ready to archive.
