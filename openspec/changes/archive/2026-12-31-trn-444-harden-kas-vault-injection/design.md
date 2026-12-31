# Design

## Context

`transport/container_scripts/inject_kas_vault.py` reads a base64 tar from stdin. It checks each member (no absolute paths, no `..`, only regular files and directories under `kas/`), replaces `kas/`, and extracts with `filter="data"`. The `data` filter removes unsafe modes, but it keeps the group and other bits the archive recorded. Credential files should be owner-only. The image runs Python 3.12, so the filter is present, but the installer does not check for it.

## Goals / Non-Goals

**Goals:** owner-only vault files regardless of archive modes; fail closed on an interpreter without the filter.

**Non-Goals:** no change to stdin delivery, the member checks, or the summary line. No fallback extraction path for old interpreters.

## Decisions

### D1. Enforce modes after extraction

After `extractall`, walk `kas/`. Apply `chmod 0600` to regular files and `chmod 0700` to directories. This does not trust the archive modes.

### D2. Interpreter guard before any write

Check `sys.version_info >= (3, 11, 4)` before the archive is opened. Below that version, refuse through the existing `_refuse` path. The current image runs Python 3.12, so the guard does not change behavior on it.

### D3. Fail closed on mode errors

If `chmod` raises, remove the partly installed `kas/` directory and refuse. A vault with unknown modes is not left in place.

## Risks / Trade-offs

- A filesystem that rejects `chmod` now refuses the sign-in instead of installing it. That is the intended trade.
- The 3.11.4 floor is a guard, not a claim about the image. The verification task records the image's actual Python version.
