# Proposal

## Why

KiroCrew v0.18.0 published 2026-12-31 (GitHub release `v0.18.0`, GHCR image
tag `0.18.0`). It ships startup/chat speed work, parallel agent work during
slow steps or approvals, ~11% lower credit use from shorter model
instructions, background long commands with a fixed 2-hour cap, webhooks,
settings restore, an extended Crew API, and security fixes for sandboxed
scheduled runs and group-chat memory isolation. The KAS engine pin is
unchanged (`0.66.179-node22.23.4`), so the sign-in wire protocol should be
unaffected. Ghostship tracks the base image pin per release (TRN-431,
TRN-440 pattern) and this upgrade follows the same path.

## What Changes

- Bump the new-crew base image pin from the KiroCrew 0.17.1 index digest
  `sha256:4036e274…` to the 0.18.0 multi-arch index digest
  `sha256:b00e76c4f53cbbcd644746a1e9ac18aa64cab43ac6089fe50ac095ba605985ff`
  (amd64 `sha256:3d5388c6…`, arm64 `sha256:05a5a952…`) in all four pin
  surfaces: admission `Containerfile` ARG default, install config default
  (`bin/lib`), `config/ghostship.yaml.example` comment, and
  `dependencies.yaml` review record.
- Re-verify the Codex container-boundary patch (TRN-441) against the 0.18.0
  source text; port the expected blocks if upstream changed them, keeping the
  fail-closed build behavior and updating the pinned fixture.
- Verify the ghostship-facing gateway contracts on 0.18.0: `/api/spawn`
  (backend field, member slots), `/api/kas-login` routes, the config schema
  keys ghostship writes, and MCP activation semantics for the academy-staged
  catalogue against the new "Always allow" defaults.
- Record the 0.18.0 behavior interactions to evaluate (not adopt): the
  30-second dashboard approval timeout, the fixed 2-hour background-command
  cap versus long crew tasks, and background long-chat summarization defaults.
- No adoption of new 0.18.0 features (webhooks, check-ins, computer use,
  settings restore) in this change.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `installation/crew-images`: the base-image pin requirement tracks 0.18.0
  instead of 0.17.1 (requirement text and its two version-named scenarios).

The Codex floor patch requirement in `crew-lifecycle/configuration` is
version-agnostic in its normative text; its fail-closed contract is unchanged
by this upgrade. If re-porting the patch to 0.18.0 upstream text changes any
spec-level behavior description, a delta is added to this change during
implementation.

## Impact

- `crews/_base/admission/Containerfile`, `bin/lib/install_main.py`,
  `bin/lib/yaml_config.py`, `config/ghostship.yaml.example`,
  `dependencies.yaml`
- `crews/_base/admission/patch_codex_container_boundary.py` +
  `tests/unit/fixtures/kirocrew-0.17.0-codex-blocks.json` (re-derived from
  0.18.0 source if the text moved) + the boundary-patch unit test
- CHANGELOG entry at release time; RELEASING.md dependency-review table row
  for the KiroCrew base image already exists and is reused
- Deployments: corsair first, carrier after explicit approval; existing crews
  keep the old image until recreated (evac first if anything matters)
