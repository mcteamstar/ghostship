# Design

## Context

Ghostship checks fleet capacity at admission but does not set resource ceilings in the crew create request.

## Goals / Non-Goals

Resolve the verified TRN-406 findings within the scope of add configurable per-crew resource ceilings. Keep unrelated Indy findings in their own tickets.

## Decisions

Use optional config with units and constraints documented in the sample. Map only explicit ceilings into the Podman request and keep capacity heuristics separate. Existing containers keep launch-time limits until recreated. Cover rootless Linux and macOS Podman delegation.

## Risks / Trade-offs

Verify the existing behavior at the affected boundary and keep unrelated callers compatible.
