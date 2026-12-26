# Design

## Context

The admission Containerfile pins the KiroCrew base image by multi-arch index digest. Each upgrade follows the same pattern: bump the digest, re-verify the DB migration seed, re-verify any Ghostship patches still apply.

v0.16.0-rc.1 research (willy crew) identified one breaking change: upstream commit `150f0d08f0` (utf-8 path fix, #48347) rewrote `f.encode()` to `_path_bytes(f)` in the signing-key seal block. The existing `patch_sandbox_seal.py` locates the block by that expression, so it no longer matches and the build fails closed. The descriptor-based override logic is unchanged; only the anchor string needs updating.

The DB migration seed is expected clean: kiro-cli 2.37.1 binary is byte-identical between RC and 0.15.x (same archive SHA-256s on both arches), so migrations 0–10 / 8 tables / 2 indexes cannot have changed. Runtime confirmation on a disposable crew is still required before the stable pin lands.

## Decisions

**Update the anchor, not the patch strategy.** The descriptor-based seal override is still necessary (upstream SELinux EACCES is unfixed). Change only the anchor expression in `patch_sandbox_seal.py` to match the new upstream code path.

**Target v0.16.1.** v0.16.0 stable shipped 2026-12-18 and the v0.16.1 hotfix followed 2026-12-19 (MCP OAuth KAS sign-in, git panel submodule filter, browser SSRF hardening). The Containerfile pin and all implementation tasks target `v0.16.1`; the RC research above remains the reference for the anchor fix.

## Open Questions

- Stable image digests — resolved 2026-12-23 from the `v0.16.1` release:
  index `sha256:a7c5bc8472bb7bffb5e83c39094a5e4863482d9aed706bbb67fdc11d847e3bbc`
  (matches the release's `stable-publication.json` `docker_digest`), amd64
  `sha256:6ae25daabaa5ad0bf51b71dbc29d810e84b70577581484c7d67429807d7ed1e1`,
  arm64 `sha256:ceaab765ce6c117bb381955260a1c5d268c2202a65ff5d5b400768cafd106862`.
  Revision `bc4211ad58d1d8023b9584984b015e7af9c697c5`; both arches label the
  bundled Kiro CLI as 2.37.1 (unchanged from v0.15.0).
- Runtime seed confirmation — boot a disposable crew from the stable image and
  verify the migrations table matches the seed before shipping. Still pending:
  the TRN-431 working host has no Podman (see tasks.md Blocked note under 2.1).
