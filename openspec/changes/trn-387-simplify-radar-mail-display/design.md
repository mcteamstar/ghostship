# Design

## Context

Radar already receives a retained mail total and one-hour buckets, and polls the existing activity endpoint independently from the fleet poll. The change is limited to how Radar presents that data.

## Goals / Non-Goals

**Goals:** Keep the fleet mail stat compact and consistent in List and Cards. Preserve a visible distinction between a successful zero count and unavailable data.

**Non-Goals:** Change the API response, endpoint, polling interval, or retained-message counting rules.

## Decisions

- Render `retained_total` as the only value. Leave the one-hour buckets available in the API but do not display them.
- Use `Mail` as the List header and Cards label. Remove the separate freshness message so the stat has no extra explanatory copy.
- Show an ellipsis while loading and an em dash when unavailable, with accessible labels and a title for those states.
- Preserve the existing activity hook and its stale-snapshot behavior; a failed refresh does not replace a previously loaded total.

## Risks / Trade-offs

- The displayed value is retained mail, not a lifetime count. The Radar documentation states this explicitly.

## Migration Plan

No API migration is needed. Rebuild and recreate the `ga-radar` container on Corsair; the prior image can be restored if the UI needs to be rolled back.
