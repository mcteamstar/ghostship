# Proposal

## Why

KiroCrew v0.16.0 brings fixes directly relevant to Ghostship operations: the embedding model download now retries cleanly on failure (addressing an observed first-task latency issue), the MCP gateway process ceiling is sized from machine memory rather than free memory, and several sandbox and work-ledger bugs are resolved. One upstream change to the sandbox seal path encoding breaks an existing Ghostship patch anchor, making it a build blocker that must be resolved before the pin can advance.

v0.16.0 stable shipped 2026-12-18; the v0.16.1 hotfix followed on 2026-12-19 (MCP OAuth sign-in on KAS, git panel submodule content-filter bypass, browser tool SSRF hardening). v0.16.1 is the pin target.

## What Changes

- Bump the KiroCrew base image pin in `crews/_base/admission/Containerfile` to v0.16.1 stable
- Update the signing-key seal anchor in `crews/spec-ops/patch_sandbox_seal.py` — an upstream utf-8 path fix rewrote the anchor expression; the descriptor-based override logic itself is unchanged
- Verify the DB migration seed is still correct against the new image (kiro-cli version and binary are expected to be unchanged from 0.15.x based on RC research, but runtime confirmation is required)
- Update `dependencies.yaml` to reflect the new pin

## Capabilities

### New Capabilities
_(none)_

### Modified Capabilities
- `installation/crew-images` — base image pin advances to v0.16.1; patch anchor update required

## Impact

- `crews/_base/admission/Containerfile` — base image digest bump
- `crews/spec-ops/patch_sandbox_seal.py` — signing-key seal anchor update
- `crews/_base/graduation/seed_kiro_db.py` — verify only; likely no change
- `dependencies.yaml` — kirocrew-image entry update
