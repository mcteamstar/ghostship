# Proposal

## Why

Credential profiles are currently split across two locations: the API key lives in
the credential store (`DATA_DIR/credentials/<backend>/<profile>.json`) while the
inference endpoint URL lives in the config file (`ghostship.yaml`). Moving to a new
machine, or sharing a profile with another operator, requires duplicating both the
key and the config entry in lockstep. If the config entry is missing, the profile
silently routes to the backend's default endpoint — the wrong destination for a
local or proxied inference profile.

## What Changes

- `ghostship auth login <backend> --profile <name> --url <endpoint>` accepts and
  persists a custom base URL alongside the API key in the credential envelope.
- `ghostship auth status` surfaces the stored URL (never the key) for each profile
  that has one.
- Route resolution checks the credential's stored URL before the config file. The
  config-side `base_url` under a backend profile retains its existing behavior and
  acts as a fallback when no URL is stored in the credential.

## Capabilities

### New Capabilities

### Modified Capabilities

- `auth/credential-profiles` — Credential envelopes may carry an optional
  `base_url`; `auth login` accepts `--url`; `auth status` reports the stored URL.
- `auth/launch-profile-selection` — Route resolution checks credential-stored URL
  first, then config, preserving backward compatibility.

## Impact

`transport/credentials.py`, `transport/inference_routes.py`,
`transport/login.py`, the `ghostship` CLI (`auth login`, `auth status`).
No breaking changes — omitting `--url` at login time preserves existing behavior.
