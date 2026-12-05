# Proposal

## Why

A stalled Podman stdin exec can block its caller indefinitely. An error during file-URL signing secret persistence can leave an open descriptor or a partially written key.

## What Changes

- Bound the raw exec handshake, input transfer, and response read with an operation deadline.
- Guarantee resource cleanup and surface a sanitized timeout through the existing error path.
- Publish a complete, private signing secret atomically and preserve the existing process-local fallback when persistence fails.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `testing/podman` covers exec deadlines and cleanup.
- `file-transfer/security` specifies the signing key's persistence and failure behavior.

## Impact

`transport/podman.py`, `transport/files.py`, and their regression tests. Successful Podman commands and existing persisted signing keys retain their current behavior.
