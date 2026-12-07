# Design

## Context

The failed-auth throttle expires entries only on the current key, unlike the separate bounded request limiter.

## Goals / Non-Goals

Resolve the verified TRN-405 findings within the scope of bound ghostship failed-auth throttle state. Keep unrelated Indy findings in their own tickets.

## Decisions

Reuse bounded expiry patterns where they fit, while keeping failed-attempt counters distinct from request quotas. Define fail-closed admission when all slots are active and check unmatched routes that reach bearer auth. Keep source attribution rules intact.

## Risks / Trade-offs

Verify the existing behavior at the affected boundary and keep unrelated callers compatible.
