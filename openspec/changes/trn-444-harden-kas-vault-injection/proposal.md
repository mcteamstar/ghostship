# Proposal

## Why

The KAS vault installer runs inside each crew. It extracts a tar archive that carries the Kiro sign-in, and it relies on two things it does not check: the tar member modes, and the interpreter having the tarfile data filter. The indy-0170 review flagged both (L2 and L3). The vault holds a live credential, so the installer should enforce its own file modes and refuse to run on an interpreter that lacks the filter.

## What Changes

- After extraction, set regular files under `kas/` to mode 0600 and directories to 0700, regardless of the modes recorded in the archive.
- Refuse to run on a Python older than 3.11.4 (the minimum for the tarfile data filter) before any file is written. Exit with status 2, as the other refusals do.
- If mode enforcement fails, remove the partly installed `kas/` directory and refuse the install.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `auth/secret-delivery`: adds requirements for the KAS vault installer's file modes and its interpreter check.

## Impact

- `transport/container_scripts/inject_kas_vault.py`
- `tests/unit/test_inject_kas_vault.py`
- Verification on a crew built from the 0.17.1 image, which runs Python 3.12 (`/usr/lib/python3.12`).
