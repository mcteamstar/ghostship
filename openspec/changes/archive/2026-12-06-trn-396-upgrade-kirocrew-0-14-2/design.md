# Design

## Context

See proposal.md for motivation. The KiroCrew image is digest-pinned in both `crews/_base/admission/Containerfile` and `transport/config.py`; ephemeral Kiro login containers use the same configured image. `seed_kiro_db.py` preloads the Kiro CLI database schema used for credential injection.

The spec-ops image applies `crews/spec-ops/patch_sandbox_seal.py` to two upstream sandbox operations. The signing-key workaround comes from TRN-312. The scratch-directory workaround uses `mount_setattr` on a descriptor after checking the mounted directory identity, because KiroCrew's pathname-based remount returned `EACCES` under rootless Podman with SELinux enforcing. The patch checks both expected source blocks exactly and fails the image build on drift.

KiroCrew 0.14.2 contains the same `mask_stages.py` scratch-root seal implementation as 0.14.1, including the upstream Linux read-only seal around writable process windows (introduced by PR #44666). The release does not change this seal. Its launcher performs the remount by pathname; testing 0.14.2 on Ghostship's rootless Podman host with SELinux enforcing returned `EACCES` (errno 13), so the descriptor-based compatibility patch remains.

The first Corsair Codex smoke test proved only that ACP could produce text. A shell dispatch failed before executing its command with `bwrap: Failed to make / slave: Operation not permitted`. This is Codex CLI's own nested command sandbox: the image-level test had only run `codex --version` under KiroCrew's wrapper and therefore had not exercised Codex shell execution. The operator's standing policy is that the crew container is the OS boundary and agents have unrestricted access within it. Set Codex ACP's documented `INITIAL_AGENT_MODE=agent-full-access`, pin KiroCrew's Codex `mode` option to `agent-full-access`, and set `agent.sandbox=off` with `sandbox_allow_unsandboxed_exec=true`. KiroCrew 0.14.2's Codex startup guard blocks this explicit posture because it assumes the credential mask is required; a version-checked image patch bypasses that guard only for Codex with effective sandbox mode `off`. Without pinning the KiroCrew ACP mode, it selects `read-only` or `external-sandbox`, which reintroduces the nested bubblewrap sandbox or per-command approval prompts. Codex can read files and credentials in its crew home. The rootless Podman container restrictions remain in force.

## Goals / Non-Goals

**Goals:** Pin one verified 0.14.2 image across builds and Transport; preserve the seeded Kiro CLI schema and credential injection; run Codex commands in ACP full-access mode without its unsupported nested bubblewrap sandbox, using the rootless Podman crew as the OS boundary; choose the scratch-seal implementation from a test on the actual supported container policy; keep rollback and existing crew data safe.

**Non-Goals:** Adopt KiroCrew 0.15 prereleases or the Bots API; relax Podman/container restrictions; replace the separate TRN-312 signing-key workaround without its own evidence; upgrade or recreate existing crew containers or home volumes.

## Decisions

- **Pin the verified image digest, not a tag.** Inspect the 0.14.2 GHCR index and each supported architecture manifest, image labels, bundled Kiro CLI, and initialized database. Keep the admission build, Transport default, and login-container image aligned. Change the database seed only if the measured schema differs.
- **Test upstream scratch sealing under Ghostship's actual policy.** Exercise the upstream 0.14.2 seal with rootless Podman and SELinux enforcing. It failed while remounting the scratch mask (`EACCES`, errno 13), before the child could start. Keep the descriptor-based scratch override, then verify writes outside assigned scratch windows fail, assigned windows remain writable, sibling scratch remains hidden, the signing key remains protected, and a seal failure prevents process startup. A generic upstream Linux namespace test is not a substitute for this environment check.
- **Remove only a proven-redundant scratch override.** The unpatched 0.14.2 upstream seal failed the real-container check, so keep the descriptor-based `ORIGINAL_DIRECTORY` replacement and its exact-block drift guard. Keep the signing-key override independently guarded.
- **Use the container as Codex's execution boundary.** New Codex crews set `INITIAL_AGENT_MODE=agent-full-access`, KiroCrew ACP `mode=agent-full-access`, `agent.sandbox=off`, and `sandbox_allow_unsandboxed_exec=true`. A version-checked patch in shared `base-admission` selects that ACP mode and bypasses KiroCrew's Codex sandbox-floor refusal only for this explicit sandbox mode. Credentials in the crew home are readable to the crew; Podman's rootless isolation, mounts, seccomp, and capabilities remain in force.
- **Keep unrelated runtime behavior unchanged.** Preserve `KC_BASE_IMAGE` overrides, per-crew MCP settings, the existing gateway path, and the descriptor-based KiroCrew seal compatibility patch. New crews use the verified pin; existing crew containers and volumes are left untouched.
- **Gate rollout on approval.** Validate with a disposable Corsair crew after the implementation is ready. Obtain explicit deployment authorization before installing or restarting the Corsair transport; Carrier is outside this change.

## Risks / Trade-offs

- **The upstream path-based remount still fails under SELinux** → Keep the descriptor-based scratch override and prove it with the existing real-container sandbox check.
- **Codex ACP ignores its initial mode or KiroCrew masks block normal workspace operations** → Treat a failed actual shell command as a release blocker; verify `INITIAL_AGENT_MODE`, the effective `agent` config, and shell/file-write execution in a fresh Corsair crew.
- **KiroCrew changes its Codex sandbox-floor guard** → Fail the image build on source drift, review the new guard, and keep the bypass limited to Codex with effective mode `off`.
- **The upstream source block changes** → Make the image build fail with the affected seal named, then update the patch only after reviewing the new launcher behavior.
- **The 0.14.2 Kiro CLI schema differs from the seed** → Update the seed and its regression tests from measured schema evidence before pinning the image.
- **Rollback cannot read newly written disposable-home state** → Test the previous 0.14.1 image against the candidate disposable home before recording the rollback path; do not alter existing homes.

## Migration Plan

1. Inspect the published 0.14.2 image digests and runtime metadata on both architectures; compare its database schema with the current seed.
2. Test native and patched scratch sealing, including Codex startup, in disposable rootless Podman/SELinux containers. Decide independently whether the scratch and signing-key replacements remain.
3. Update the digest pins and release records. Build the new spec-ops image and run the relevant unit, integration, and isolated E2E checks.
4. After explicit authorization, install and validate on Corsair with a fresh disposable crew only. Leave existing crews, volumes, and Carrier unchanged.
5. Roll back new launches by restoring the previous 0.14.1 digest and matching seed. Confirm that image can read the disposable candidate home before declaring rollback compatible.
