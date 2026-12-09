# Design

## Context

Caddy registration can exhaust retries while launch still advertises a dashboard URL.

## Goals / Non-Goals

Resolve the verified TRN-404 findings within the scope of report dashboard routing failures accurately. Keep unrelated Indy findings in their own tickets.

## Decisions

Return explicit registration results and separate crew readiness from dashboard readiness. Handle a lost response safely by checking the existing route before port release or reuse. Exercise the deployed auth gate separately from existing unit coverage.

## Risks / Trade-offs

Verify the existing behavior at the affected boundary and keep unrelated callers compatible.
