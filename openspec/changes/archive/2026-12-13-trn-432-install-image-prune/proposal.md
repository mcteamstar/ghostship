# Proposal

## Why

Each install run builds 5–6 images, leaving the previous generation as dangling layers. Over months of upgrades these accumulate — carrier had 509 images consuming 34 GB before manual intervention. There is no automated cleanup and no operator-facing way to request it.

## What Changes

- Add a `--prune` flag to `install_main.py`, available via all three entry points: `./install.sh --prune`, `ghostship install --prune`, and `ghostship upgrade --prune`
- When passed, after a successful build, remove dangling images that carry the `org.ghostship.image=true` label — scoped entirely to images ghostship built, nothing else on the Podman instance
- Add `org.ghostship.image=true` to all `podman build` calls so every ghostship image is identifiable by label

## Capabilities

### New Capabilities
_(none)_

### Modified Capabilities
- `installation`: build step gains an opt-in `--prune` flag that removes the previous generation of ghostship images after a successful build
- `cli`: `ghostship upgrade` and `ghostship install` accept and forward `--prune`

## Impact

- `bin/lib/install_main.py` — parse `--prune`; add `--label org.ghostship.image=true` to all `podman build` calls; run scoped prune after successful build when flag is set
- `bin/install.sh` usage comment — document `--prune`
- `ghostship` CLI help text for `upgrade` and `install` subcommands — mention `--prune`
- `docs/configuration.md` — document the flag
