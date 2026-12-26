# Design

## Context

The Radar fleet UI splits crews into three display groups (Active, Asleep, Other) and two filter states (Active, Asleep) using `status === "running"` checks scattered across four files:
- `fleet/order.ts` — `orderFleet` split
- `App.tsx` — `matchesStatus` branch, group label, and page title count
- `components/Badges.tsx` — running status badge label
- `components/FleetSummary.tsx` — running count and summary labels

`"launching"` is a transient status the transport emits while a crew container is starting. It is not `"running"`, so it currently falls into the inactive/Other bucket.

## Goals / Non-Goals

**Goals:** Placing launching crews alongside running ones everywhere active state is computed; renaming the group/filter to "Afloat"; reframing the fleet summary as a launch-capacity readout.

**Non-Goals:** Changing how `"launching"` affects gateway warnings, the Needs attention filter, or the backend `active_crews` field — those are separate concerns.

## Decisions

**Single `isActiveCrew` helper in `crewState.ts`** rather than duplicating `status === "running" || status === "launching"` at each call site. `crewState.ts` is already the home for per-crew display rules. Putting `isActiveCrew` there keeps all crew-state logic in one place and makes future status additions a one-line change.

**"Afloat" as the label** for the running/launching group — fits both the ghost and ship themes, distinguishes it from "Active tasks" (a separate concept in the detail panel), and reads naturally alongside "Asleep".

**Fleet summary shows only launch-capacity stats** (Afloat, Free Memory, Free Disk). The Asleep count is dropped: it adds no signal about whether a launch is possible, and operators can read it from the table group heading. The labels use title case ("Free Memory", "Free Disk") for consistency.

## Risks / Trade-offs

- If the transport introduces additional transitional statuses (e.g. `"stopping"`) they will need to be evaluated against `isActiveCrew` explicitly. The helper makes that decision visible and centralised rather than hidden in scattered conditionals.
- Gateway warnings currently fire for any non-stopped crew with `gateway_healthy === false`. A launching crew whose gateway isn't up yet would show "Gateway unreachable." This is an existing quirk, not introduced by this change, and left for a follow-on.
