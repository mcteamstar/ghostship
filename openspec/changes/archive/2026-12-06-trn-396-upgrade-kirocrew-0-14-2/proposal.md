# Proposal

## Why

Ghostship currently pins KiroCrew 0.14.1, while stable 0.14.2 is available. Verify the candidate and its database/auth compatibility, retaining the descriptor-based seal fix where upstream still fails under rootless Podman and SELinux. Corsair testing exposed a Codex shell failure because Codex CLI tried to create a nested bubblewrap namespace, followed by a KiroCrew startup guard that rejected the operator's container-only execution policy. Configure Codex ACP's documented full-access mode, use the rootless Podman crew container as Codex's OS boundary, and add a version-checked Codex-only compatibility patch for KiroCrew 0.14.2; verify a real shell command end to end.

## What Changes

- Verify and pin the stable KiroCrew 0.14.2 multi-architecture image by immutable digest, including its bundled Kiro CLI and database schema.
- Review the 0.14.2 release changes that affect Ghostship's gateway, authentication, Codex ACP, sandbox, MCP, and persisted crew homes; distinguish release changes from behavior already present in 0.14.1.
- Configure Codex ACP to use `agent-full-access` and KiroCrew `agent.sandbox=off` so the shell tool does not create an unsupported nested bubblewrap sandbox and the rootless Podman crew is the OS boundary. Patch the KiroCrew 0.14.2 Codex-only sandbox-floor refusal with an exact-source build guard; document that Codex can read credentials in its crew home.
- Test the upstream scratch-root seal and Codex startup in a fresh Ghostship crew under rootless Podman with SELinux enforcing. Keep the descriptor-based local scratch patch unless upstream passes this environment-specific check; keep the signing-key seal independently protected.
- Update image records, documentation, OpenSpec, and changelog with verified image and runtime evidence. Preserve existing crew volumes and a compatible rollback path.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `installation/crew-images`: advance the required base-image version to 0.14.2 and specify the compatibility and validation gate for Codex scratch sealing.

## Impact

The KiroCrew image pin and Codex compatibility patch in the shared admission image, `transport/config.py`, Codex launch environment and KiroCrew sandbox configuration, `crews/spec-ops/patch_sandbox_seal.py` and its image-build guard, the Kiro CLI database seed, `dependencies.yaml`, installation/runtime documentation, crew lifecycle and installation specs, and the current changelog. Existing crew containers and home volumes remain unchanged.
