# Tasks

## 0. Record stable digests

- [x] 0.1 Monitor https://github.com/kirodotdev/kirocrew/releases for v0.16.1 stable (shipped 2026-12-19). Record the stable multi-arch index digest and per-arch digests (amd64, arm64) before proceeding.
  > Recorded 2026-12-23: index `sha256:a7c5bc8472bb7bffb5e83c39094a5e4863482d9aed706bbb67fdc11d847e3bbc`
  > (matches the release's `stable-publication.json` `docker_digest`), amd64
  > `sha256:6ae25daabaa5ad0bf51b71dbc29d810e84b70577581484c7d67429807d7ed1e1`,
  > arm64 `sha256:ceaab765ce6c117bb381955260a1c5d268c2202a65ff5d5b400768cafd106862`.
  > Revision `bc4211ad58d1d8023b9584984b015e7af9c697c5`; both arches label Kiro
  > CLI 2.37.1. Full record in design.md and the Containerfile upgrade comment.

## 1. Update sandbox seal patch

- [x] 1.1 In `crews/spec-ops/patch_sandbox_seal.py`, update the signing-key seal anchor from `f.encode()` to `_path_bytes(f)` to match upstream commit `150f0d08f0`. Verify the build completes without an anchor-mismatch error.
  > Verified 2026-12-23: `patch()` applies cleanly to the exact upstream v0.16.1
  > `src/kiro_crew/sandbox_launcher_parts/mask_stages.py` (tag `v0.16.1` = commit
  > `bc4211ad` = the image's `org.opencontainers.image.revision`), both anchors match
  > exactly once, and `tests/unit/test_sandbox_seal_patch.py` passes (6/6). The full
  > `podman build` itself is pending — see the Blocked note under task 2.1.

## 2. Bump the base image pin

- [ ] 2.1 In `crews/_base/admission/Containerfile`, update the `KC_BASE_IMAGE` default digest to the stable v0.16.1 index digest. Add the upgrade comment following the existing pattern (version, CLI version, digests, verification date). Verify `podman build` completes on both amd64 and arm64.
  > Pin, upgrade comment, and the coupled config-default sync
  > (`transport/config.py`, `tests/unit/test_config.py`, `docs/configuration.md`,
  > `docs/architecture.md`) are committed 2026-12-23.
  >
  > **Blocked (host capability):** the TRN-431 working host has no Podman and no
  > root, so `podman build` on amd64/arm64 cannot run here. Build verification
  > must happen on a Podman-capable host before this task can be checked off.

## 3. Verify DB migration seed

- [ ] 3.1 Boot a disposable crew from the new image and verify the `migrations` table has 11 rows (versions 0–10), 8 tables, and 2 indexes matching `seed_kiro_db.py`. If unchanged, no edit needed — record confirmation in the Containerfile comment. If changed, update the seed and its focused schema test.
  > **Blocked (host capability):** the runtime check needs a disposable crew,
  > which needs Podman; this host has neither Podman nor root (see the note
  > under 2.1). Static evidence gathered 2026-12-23: both v0.16.1 arch images
  > label the bundled Kiro CLI as 2.37.1 — identical to v0.15.0, whose archive
  > hashes the seed docstring records — so a schema change is not expected,
  > but the runtime confirmation is still required before the pin ships.

## 4. Update dependencies

- [x] 4.1 Update `dependencies.yaml` — kirocrew-image entry to v0.16.1 stable, Kiro CLI version, and verification notes. Verify `python3 scripts/dependency_check.py` passes.
  > Updated 2026-12-23: kirocrew-image and kiro-cli entries moved to v0.16.1
  > with honest verification notes (runtime seed/build checks recorded as
  > pending). `scripts/dependency_check.py validate` passes (47 components,
  > 36 discovered inputs, declarations and derived links PASS); `check` exits
  > 0 and resolves the pinned digest against upstream candidate v0.16.1
  > (overall report INCOMPLETE on unrelated upstream lookups/pagination).

## 5. Smoke test

- [ ] 5.1 Launch a fresh kiro crew and a fresh codex crew from the updated image. Dispatch a simple task to each and verify completion. Confirm no first-task latency regression.
  > **Blocked (host capability):** launching crews needs Podman and backend
  > credentials, neither available on this host. Must run on a runtime-capable
  > host after task 2.1's build verification.

## Workflow follow-up

- Assimilate once smoke test passes and the PR is merged.
