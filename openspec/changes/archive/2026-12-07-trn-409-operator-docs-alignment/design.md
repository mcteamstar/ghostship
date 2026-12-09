# Design

## Context

The operator docs contain stale listener, socket, model and CI guidance. A few examples use nonreserved domains or incidental site-specific names.

## Goals / Non-Goals

Resolve the verified TRN-409 findings within the scope of align ghostship docs with installed behavior. Keep unrelated Indy findings in their own tickets.

## Decisions

Use the installer, runtime config, CI workflow and image pins as references. Describe host-facing ports separately from Portal listeners. Preserve TRN identifiers and historical evidence while generalizing incidental names and using reserved examples. Leave runtime behavior unchanged.

## Risks / Trade-offs

Verify the existing behavior at the affected boundary and keep unrelated callers compatible.
