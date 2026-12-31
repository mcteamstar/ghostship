# Design

## Context

Radar tests live in `radar/web/test/app/` and run under Vitest. The fleet table groups crews. Each row and card shows the crew composition followed by `crew.acp_backend || "kiro"`. The transport's monitors set `status` to `auth_required` (`transport/monitors.py` line 434). Radar source does not reference `auth_required`, so that status renders through the generic path.

## Goals / Non-Goals

**Goals:** pin both current behaviors with tests.

**Non-Goals:** no radar redesign and no change to the transport status set.

## Decisions

### D1. Test current behavior first

Write both tests against the current rendering. A failing test would mean the current label or status text is wrong, and that becomes a separate ticket.

### D2. The "kiro" fallback stays

The fallback label is the transport default. Changing it is out of scope.

## Open Questions

- Should a crew in `auth_required` show a distinct label or action in the fleet table? Default: no change. Decide before any UI work.

## Risks / Trade-offs

- Pinning the generic rendering of `auth_required` locks in a label that may change later. Keep the assertion on the status text, not on styling.
