# Design

## Context

A failed cleanup removed Corsair’s registry entry while leaving its container and volumes. Launch can also race with nuke or another launch of the same ID.

## Goals / Non-Goals

Resolve the verified TRN-401 findings within the scope of make crew launch and nuke safe to retry. Keep unrelated Indy findings in their own tickets.

## Decisions

Use a stable per-ID operation guard or ownership token across placeholder, provisioning, cleanup, and publication. Track pending resources and hold reuse until cleanup commits. Release routes and ports only when their ownership is safe to release. Do not hold the global registry lock across Podman calls.

## Risks / Trade-offs

Verify the existing behavior at the affected boundary and keep unrelated callers compatible.
