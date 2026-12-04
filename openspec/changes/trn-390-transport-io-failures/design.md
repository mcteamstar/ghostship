# Design

## Context

The attached Podman exec uses a separately opened Unix socket and therefore cannot inherit the HTTP client's timeouts. File URL signing currently writes directly to the final path during Transport startup.

## Goals / Non-Goals

Bound operator-facing failures and preserve the existing output and secret storage contracts. The existing callers and file URL token format remain compatible.

## Decisions

1. Set an overall monotonic deadline for the raw socket portion of stdin exec. Set the socket timeout to the remaining budget before each blocking operation, including connect, upgrade reads, input writes, and final reads. Use one socket ownership scope for cleanup. Surface a timeout before the existing generic write-side error handler can consume it. Preserve the Podman HTTP client's timeouts for creation and completed-command exit inspection. A socket timeout reports an unknown command outcome without automatic replay.
2. Write the entire secret to a private sibling temporary file, then publish it atomically. Reuse a valid persistent key if another initializer wins publication. Close the temporary file and clean up on every exit. Keep the environment override and the logged process-local fallback.
3. Use deterministic fake socket and fault-injection tests for stalls, short writes, and write failures. Reuse the existing success coverage where it exists and keep error assertions free of secret material.

## Risks / Trade-offs

- A slow command can hit the deadline. Use the established checked-exec timeout as the initial default and include the failed phase in the diagnostic.
- A timed-out command may finish inside its container. Avoid replay and leave recovery to the existing caller.

## Migration Plan

Keep the current key format, path, and permissions. A normal restart after upgrade keeps the current valid key.
