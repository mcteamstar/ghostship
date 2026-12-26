# Proposal

## Why

The Radar fleet UI groups crews into Active, Asleep, and Other. Currently "Active" only matches `status === "running"`, so a crew in the `launching` state — actively coming up — falls into the "Other" bucket. Operators lose visibility on starting crews and the active count in the page title undercounts the fleet.

Additionally, this change takes the opportunity to refine the fleet header and labelling:
- The "Active" group and filter are renamed **Afloat** — a name that fits both the ghost and ship themes.
- The fleet summary header is reframed as a launch-capacity readout: it shows **Afloat** (slot usage), **Free Memory**, and **Free Disk** — the three constraints that gate a launch. The Asleep count is removed from the header as it adds no capacity signal; it already appears as a table group.

## What Changes

- The fleet ordering split now treats `"launching"` as an active state alongside `"running"`, placing launching crews in the Afloat group.
- The Afloat status filter button matches both `"running"` and `"launching"`.
- The fleet group heading, filter button, fleet summary stat, and status badge all use the label **Afloat** for running/launching crews.
- The fleet summary drops the Asleep count and uses the labels **Afloat**, **Free Memory**, **Free Disk**.
- A shared `isActiveCrew(crew)` helper in `crewState.ts` centralises the active-state definition so all call sites stay in sync.

## Capabilities

### New Capabilities

_(none)_

### Modified Capabilities

- `transport/radar-ui`: The triage placement requirement, fleet summary labels, and filter names all change as described above.

## Impact

- `radar/web/src/fleet/crewState.ts` — new exported `isActiveCrew` helper
- `radar/web/src/fleet/order.ts` — `orderFleet` uses `isActiveCrew` for the active/inactive split
- `radar/web/src/App.tsx` — filter type, `matchesStatus`, group label, and page title count updated
- `radar/web/src/components/Badges.tsx` — running status badge label `Active` → `Afloat`
- `radar/web/src/components/FleetSummary.tsx` — labels and counts updated; Asleep stat removed
- `radar/web/test/app/fleet-table.test.tsx` — new test covering the launching grouping and title count
