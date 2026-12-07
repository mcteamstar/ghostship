# Design

## Context

Radar’s inspector tests leave gaps around a successful snapshot followed by failed refresh, row filtering, mailbox search, and history.

## Goals / Non-Goals

Resolve the verified TRN-408 findings within the scope of cover radar filtering, navigation and refresh recovery. Keep unrelated Indy findings in their own tickets.

## Decisions

Use the existing Vitest app fixtures and retained-snapshot patterns. Test user-visible rows, selection, URL and notices. Extend scenarios without changing product behavior; report any newly uncovered product bug separately.

## Risks / Trade-offs

Verify the existing behavior at the affected boundary and keep unrelated callers compatible.
