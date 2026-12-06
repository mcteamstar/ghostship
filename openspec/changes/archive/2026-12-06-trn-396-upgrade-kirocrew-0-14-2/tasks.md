# Tasks

## 1. Verify the 0.14.2 release image

- [x] 1.1 Record the v0.14.2 GHCR index and amd64/arm64 manifest digests, image labels, bundled Kiro CLI version, and release changes affecting Ghostship; verify the recorded image revision matches the published release.
- [x] 1.2 Initialize the Kiro CLI database from each supported architecture and compare migrations, tables, and indexes with `crews/_base/graduation/seed_kiro_db.py`; update the seed only if needed, then verify it with `tests/unit/test_seed_kiro_db.py` and the auth-injection checks.

## 2. Resolve scratch sealing for Codex

- [x] 2.1 Test the unpatched v0.14.2 scratch-root seal in a disposable rootless Podman container with SELinux enforcing; record its `EACCES` failure, then verify the retained candidate seal makes outside-window writes fail with `EROFS`, assigned windows writable, siblings hidden, and the signing key protected.
- [x] 2.2 Set Codex ACP `INITIAL_AGENT_MODE=agent-full-access` and KiroCrew ACP `mode=agent-full-access`; set KiroCrew `agent.sandbox=off` and `sandbox_allow_unsandboxed_exec=true`; add version-checked Codex-only mode/floor patches; verify an unprompted shell command and workspace write inside the rootless Podman crew.
- [x] 2.3 Based on those results, remove only the scratch-specific replacement if upstream passes, or retain the descriptor-based override if it fails; keep the signing-key patch independently guarded. Update `tests/integration/test_codex_sandbox.py` and `tests/unit/test_sandbox_seal_patch.py` to verify the selected behavior and fail-closed drift handling.

## 3. Pin and document the candidate

- [x] 3.1 Set the verified immutable 0.14.2 index digest in `crews/_base/admission/Containerfile` and `transport/config.py`; preserve `KC_BASE_IMAGE` overrides and verify both defaults and login containers resolve to the same image.
- [x] 3.2 Update the seed annotation if required, `dependencies.yaml`, runtime and configuration documentation, architecture notes, and changelog with the measured image, CLI, database, sandbox, and compatibility results; verify `python3 scripts/dependency_check.py validate` and the relevant config tests pass.

## 4. Validate the fresh-crew upgrade and rollback

- [x] 4.1 Build the candidate spec-ops image and verify its base digest, architecture, bundled CLI, and final sandbox patch state; run the image-level Codex sandbox integration test successfully.
- [x] 4.2 Run the relevant unit, integration, and isolated E2E suites; record commands, results, and any credential or architecture coverage limits on TRN-396.
- [x] 4.3 After explicit deployment authorization, install the candidate on Corsair and validate a fresh disposable crew for transport health, authenticated Codex dispatch, successful shell execution, and a workspace file write; confirm no existing crew or home volume changed and leave Carrier untouched.
- [x] 4.4 Test the 0.14.1 image against the disposable candidate home and document a compatible rollback to the previous digest and matching seed before closing TRN-396.

Corsair check (2026-12-06): the 0.14.2 candidate and final Codex compatibility patch are installed; Transport health passes. The initial smoke shell hit `bwrap: Failed to make / slave: Operation not permitted`. With `agent.sandbox=off`, KiroCrew 0.14.2 refused startup; after bypassing that floor, KiroCrew still selected `read-only` and the agent asked for write approval. The shared image patch now pins Codex's required and preferred ACP mode to `agent-full-access`, bypasses the Codex sandbox-floor check only for effective `sandbox=off`, and removes KiroCrew's obsolete read-only-mode notice. After refreshing the Corsair Codex credential on 2026-12-06, a fresh Codex crew dispatched successfully through the native Corsair MCP tools, ran `CODEX_MCP_SHELL_OK`, and created/read back `.codex-mcp-smoke` with exact contents `CODEX_MCP_WRITE_OK`, with no approval prompt. The earlier failed-config crew was nuked on Corsair after approval. Other existing crews remain present; Carrier was not changed.

Local and Linux validation (2026-12-06): `.venv/bin/python -m pytest tests/unit` — 2,221 passed, 4 skipped. `podman --connection ghost-academy run --rm -i --security-opt no-new-privileges --cap-drop SYS_ADMIN --cap-drop NET_RAW -v /home/kirocrew --entrypoint python3 localhost/spec-ops:latest - < tests/integration/test_codex_sandbox.py` — passed. On Linux rootless Podman (`gpc.penguin-piano.ts.net`), `bash tests/e2e/isolated/run.sh` passed: isolated service flows, Radar typecheck/build, both Playwright tests, required-flow failure probes, and forced-failure cleanup. The E2E uses a deterministic fake ACP adapter; live authenticated Codex dispatch and shell/write behavior are covered separately by the Corsair native MCP smoke. `openspec validate trn-396-upgrade-kirocrew-0-14-2`, `python3 scripts/dependency_check.py validate`, and `git diff --check` — passed.

## Workflow follow-up

- Sync the verified `installation/crew-images` delta and archive the change after implementation review.
