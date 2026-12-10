# Proposal

## Why

The ghostship spec-ops image fetches `.agents` at build time using `ARG AGENTS_REF="main"`. Now that `.agents` publishes stable semver tags (`v1.1.0`, `v2.0.0`), there is no reason to track a floating branch — every image rebuild could silently pull a different executor version.

## What Changes

- Change `ARG AGENTS_REF="main"` to `ARG AGENTS_REF="v2.0.0"` in `crews/spec-ops/Containerfile` in ghostship. `v2.0.0` is the current latest stable release and is compatible with kiro-cli 2.x (the structural changes in v2 — prompts dropped in favour of skills — do not affect ghostship usage).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None — the behavior requirement is already specified in `pro-executor-consumer-pinning` (from `pro-24-stable-releases`). `skip_specs: true` is set.

## Impact

- `crews/spec-ops/Containerfile` in `mcteamstar/ghostship`
- Subsequent `ghostship install` runs build the spec-ops image with the pinned `v2.0.0` executor ref
