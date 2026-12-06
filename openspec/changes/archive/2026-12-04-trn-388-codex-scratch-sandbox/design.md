# Design

## Context

TRN-312 made Codex require KiroCrew's inner sandbox and patched the signing key mask in the `spec-ops` image. The directory seal uses a separate path through the KiroCrew launcher. On Corsair, namespace setup and the initial bind succeeded, then the read-only remount of the scratch mask returned `EACCES`.

## Goals / Non-Goals

- Preserve scratch window isolation and the existing credential mask under the current container policy.
- Make failures in sandbox setup or upstream patch compatibility visible before an agent can start with weaker restrictions.
- Scope the compatibility patch to sealing the existing masks. Backend authentication, ACP mode selection, governance policy contents, and the outer container policy are outside its scope.

## Decisions

1. **Seal the directory mount by descriptor.** Extend `crews/spec-ops/patch_sandbox_seal.py` where the launcher has already bound the empty scratch mask and mounted the assigned windows. Open the mask with `O_PATH | O_NOFOLLOW | O_DIRECTORY`, verify that the descriptor refers to the recorded stand-in, and apply `mount_setattr` with `AT_EMPTY_PATH` and `MOUNT_ATTR_RDONLY`. It changes only the target mount's read-only flag, preserving the other mount flags and the writable child mounts. Check that the name still resolves to the same stand-in afterward. Missing or changed identity and syscall failures stop the launcher.
2. **Retain KiroCrew's startup checks.** `sandbox=auto` and `sandbox_allow_unsandboxed_exec=false` remain the effective Codex settings. In a disposable diagnostic, disabling SELinux labeling made the legacy remount succeed. Sealing by descriptor also succeeded with labeling enforced, so the image can ship the fix without changing the container policy.
3. **Treat the patch as temporary compatibility code.** Match both original KiroCrew sealing blocks exactly once. A changed or duplicated block requires review when rebuilding against a new base. Retire the local patch when the same isolation and startup checks pass with an upstream fix.

## Risks / Trade-offs

- **Kernel and architecture support** → The local patch uses the existing Linux syscall path for `aarch64` and `x86_64`. If the syscall is unavailable or refused, the launcher reports failure and refuses to start the agent. The live result is from Corsair.
- **A successful gateway health check misses agent startup failures** → Verify the masks in a disposable image test and run a real authenticated Codex dispatch from a freshly created crew.
- **An existing crew keeps its old image** → Validate new builds with a fresh crew and use the normal crew lifecycle for any later workspace migration.

## Rollout and verification

Rebuild and install `spec-ops` with the standard installer. Corsair ran the rebuilt image based on KiroCrew 0.14.1. A disposable rootless container with SELinux enforcing verified the signing key mask, scratch isolation, persistent private writes, and refusal to start after a simulated failure in either sealing syscall. The focused sandbox and lifecycle suites passed 97 tests.

Fresh crew `codex-scratch-seal-smoke` ran Codex ACP 2.13.0 with authenticated dispatch and pickup. Task `9ed1f93f4f8e4e29` completed five separate tool calls and returned `CODEX_SMOKE_OK`. The output retrieved through the transport matched the supplied fixture byte for byte. The first attempt used the transport's filesystem path. The successful retry used the crew's mounted workspace path.

If the rebuilt image needs to be withdrawn, selecting the previous known working crew image for new launches restores its previous behavior. The immediately preceding unpatched KiroCrew 0.14.1 build exhibited the scratch error. Existing crew containers are tied to their launch image.
