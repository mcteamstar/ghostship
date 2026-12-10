# Proposal

## Why

Ghostship is pinned to KiroCrew 0.14.3. KiroCrew 0.15.0 ships two fixes relevant to this stack:

1. **Codex ACP MCP mounting** — Codex spawn sessions now start only the MCP servers KiroCrew mounts, not those in the harness's own config. On 0.14.3, playwright is not projected into codex ACP spawn sessions at all (confirmed from session trace). This change is expected to fix it.
2. **Bot chats on Kiro CLI** — no longer fail with "Agent mode 'kirocrew-mate-conductor' is not available" (unblocks TRN-414).
3. **OpenAI Responses provider + Bot tools** — sessions that mount Bot tools now answer instead of replying empty.

0.15.0 is currently at rc.6. Upgrade corsair to rc.6, verify playwright works in codex spawn sessions, and confirm Bot chats start on Kiro CLI.

**Note:** KiroCrew 0.15.0 moved the base image from Debian to Amazon Linux 2023, requiring a full Containerfile migration. The initial smoke test passed for kiro (skills + playwright). Full AL2023 compatibility coverage (toolchains, mail, patch scripts, container scripts) is tracked in tasks 4–9.

## What Changes

- Pin `kc_base_image` in `transport/config.py` to the KiroCrew 0.15.0-rc.6 index digest: `sha256:7cdae540db22c6be01c0b9fb02d7e631693892b5d5e101da289c95eb59dad2b4`
- Inspect the rc.6 image: record arm64/amd64 manifest digests, bundled Kiro CLI version, and any schema changes to `seed_kiro_db.py`
- Rebuild and reinstall corsair, run skills + playwright smoke test on both kiro and codex crews

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None — `skip_specs: true`. No spec-level behavior change; this is an image pin bump.

## Impact

- `transport/config.py` in `mcteamstar/ghostship`
- Corsair and carrier spec-ops image rebuild on next `ghostship install` / deploy
- If playwright now works in codex sessions, that resolves the gap found in TRN-417 testing
