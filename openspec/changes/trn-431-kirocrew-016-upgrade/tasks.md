# Tasks

## 0. Record stable digests

- [ ] 0.1 Monitor https://github.com/kirodotdev/kirocrew/releases for v0.16.1 stable (shipped 2026-12-19). Record the stable multi-arch index digest and per-arch digests (amd64, arm64) before proceeding.

## 1. Update sandbox seal patch

- [x] 1.1 In `crews/spec-ops/patch_sandbox_seal.py`, update the signing-key seal anchor from `f.encode()` to `_path_bytes(f)` to match upstream commit `150f0d08f0`. Verify the build completes without an anchor-mismatch error.
  > Verified 2026-12-23: `patch()` applies cleanly to the exact upstream v0.16.1
  > `src/kiro_crew/sandbox_launcher_parts/mask_stages.py` (tag `v0.16.1` = commit
  > `bc4211ad` = the image's `org.opencontainers.image.revision`), both anchors match
  > exactly once, and `tests/unit/test_sandbox_seal_patch.py` passes (6/6). The full
  > `podman build` itself is pending — see the Blocked note under task 2.1.

## 2. Bump the base image pin

- [ ] 2.1 In `crews/_base/admission/Containerfile`, update the `KC_BASE_IMAGE` default digest to the stable v0.16.1 index digest. Add the upgrade comment following the existing pattern (version, CLI version, digests, verification date). Verify `podman build` completes on both amd64 and arm64.

## 3. Verify DB migration seed

- [ ] 3.1 Boot a disposable crew from the new image and verify the `migrations` table has 11 rows (versions 0–10), 8 tables, and 2 indexes matching `seed_kiro_db.py`. If unchanged, no edit needed — record confirmation in the Containerfile comment. If changed, update the seed and its focused schema test.

## 4. Update dependencies

- [ ] 4.1 Update `dependencies.yaml` — kirocrew-image entry to v0.16.1 stable, Kiro CLI version, and verification notes. Verify `python3 scripts/dependency_check.py` passes.

## 5. Smoke test

- [ ] 5.1 Launch a fresh kiro crew and a fresh codex crew from the updated image. Dispatch a simple task to each and verify completion. Confirm no first-task latency regression.

## Workflow follow-up

- Assimilate once smoke test passes and the PR is merged.
