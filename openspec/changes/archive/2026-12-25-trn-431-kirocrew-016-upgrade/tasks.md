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

- [x] 2.1 In `crews/_base/admission/Containerfile`, update the `KC_BASE_IMAGE` default digest to the stable v0.16.1 index digest. Add the upgrade comment following the existing pattern (version, CLI version, digests, verification date). Verify `podman build` completes on both amd64 and arm64.
  > Pin, upgrade comment, and the coupled config-default sync
  > (`transport/config.py`, `tests/unit/test_config.py`, `docs/configuration.md`,
  > `docs/architecture.md`) are committed 2026-12-23.
  >
  > **arm64 verified 2026-12-24:** full `./install.sh` build on corsair
  > (ghost-academy, arm64) completed clean — new base pulled, seal patch
  > applied (fail-closed), seed step ran.
  > **amd64 verified 2026-12-25:** carrier (starport/vm23) deploy via
  > `adjutant/hyperv/deploy.sh starport` at submodule tip 36bed607 —
  > full image build completed on amd64, transport healthy at
  > <deploy-host>.your-tailnet.ts.net.

## 3. Verify DB migration seed

- [x] 3.1 Boot a disposable crew from the new image and verify the `migrations` table has 11 rows (versions 0–10), 8 tables, and 2 indexes matching `seed_kiro_db.py`. If unchanged, no edit needed — record confirmation in the Containerfile comment. If changed, update the seed and its focused schema test.
  > Verified 2026-12-24 on corsair: disposable crew `kc0161-dbcheck` (codex
  > backend, new 0.16.1 image) queried `/home/kirocrew/.local/share/kiro-cli/
  > data.sqlite3` — 11 migrations (versions 0–10), 8 tables, 2 conversation
  > indexes, table names exactly matching `seed_kiro_db.py`. MATCH — no seed
  > edit needed. Confirmation recorded in the Containerfile upgrade comment.

## 4. Update dependencies

- [x] 4.1 Update `dependencies.yaml` — kirocrew-image entry to v0.16.1 stable, Kiro CLI version, and verification notes. Verify `python3 scripts/dependency_check.py` passes.
  > Updated 2026-12-23: kirocrew-image and kiro-cli entries moved to v0.16.1
  > with honest verification notes (runtime seed/build checks recorded as
  > pending). `scripts/dependency_check.py validate` passes (47 components,
  > 36 discovered inputs, declarations and derived links PASS); `check` exits
  > 0 and resolves the pinned digest against upstream candidate v0.16.1
  > (overall report INCOMPLETE on unrelated upstream lookups/pagination).

## 5. Smoke test

- [x] 5.1 Launch a fresh kiro crew and a fresh codex crew from the updated image. Dispatch a simple task to each and verify completion. Confirm no first-task latency regression.
  > Verified 2026-12-24 on corsair: codex crew `kc0161-test` completed a
  > smoke task in 25s; kiro crew `kc0161-kirosmoke` (identity-center
  > credentials) completed the same task in 9s. Full e2e (`kc0161-e2e`:
  > supply → branch → commit → evac → verified) also passed on codex.
  > kiro-cli 2.37.1 confirmed in both. No first-task latency regression.

## Workflow follow-up

- Assimilate once smoke test passes and the PR is merged.
