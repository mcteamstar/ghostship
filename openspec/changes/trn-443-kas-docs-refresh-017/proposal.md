# Proposal

## Why

Several docs still describe the pre-0.17 Kiro path: kiro-cli, a pinned image from 0.14.2, and a pending seed check. The one-time Kiro re-sign-in after the upgrade and the dispatch readiness guard are not documented. The indy-0170 review found these as H4 to H7, and the wording items as M9 to M13 and L8 to L11. Two of them (H4 and H5) describe work as not yet done when it has shipped.

## What Changes

- Correct the stale claims in `docs/architecture.md`, `docs/configuration.md`, `docs/troubleshooting.md` and `README.md`.
- Document the one-time Kiro re-sign-in and the `kas_api_key_first` precedence rule in `docs/auth.md`.
- Document the dispatch readiness guard, and add a troubleshooting entry for a blocked Kiro dispatch.
- Correct the removal claim in `docs/troubleshooting.md`. `_read_auth_from_crew` was removed. `_inject_auth` still exists, and it now installs the KAS vault bundle.
- Update the manual dedicated-machine procedure. The legacy `ga-kiro-auth` file is ignored, and a new Test 8 covers Kiro sign-in on 0.17.x.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. This change documents existing behavior and changes no requirements. It sets `skip_specs: true`.

## Impact

- `docs/architecture.md` (lines 15 and 69), `docs/configuration.md` (lines 27, 149 to 150, 194, 474, 572, 584 and 608), `docs/auth.md`, `docs/troubleshooting.md` (lines 355 to 363), `README.md` (line 47)
- `tests/manual/MANUAL_TEST_DEDICATED_MACHINE.md` (lines 138 and 141, and a new Test 8)
- No code changes.
