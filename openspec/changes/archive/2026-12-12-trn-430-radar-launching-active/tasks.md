# Tasks

## 1. Shared helper

- [x] 1.1 Add `isActiveCrew(crew: Crew): boolean` to `radar/web/src/fleet/crewState.ts` returning `true` for `"running"` or `"launching"` status. Verify it is exported and `npx vitest run` passes.

## 2. Fleet ordering

- [x] 2.1 Import `isActiveCrew` in `radar/web/src/fleet/order.ts` and replace the `status === "running"` / `status !== "running"` split in `orderFleet` with `isActiveCrew` / `!isActiveCrew`. Verify `npx vitest run` passes.

## 3. App filter, group label, and title

- [x] 3.1 In `radar/web/src/App.tsx`: rename filter value and group label `"Active"` → `"Afloat"`, update `matchesStatus` Afloat branch to use `isActiveCrew`, update page title count filter to use `isActiveCrew`. Verify `npx vitest run` passes.

## 4. Status badge

- [x] 4.1 In `radar/web/src/components/Badges.tsx`: rename running badge label `"Active"` → `"Afloat"`. Verify `npx vitest run` passes.

## 5. Fleet summary

- [x] 5.1 In `radar/web/src/components/FleetSummary.tsx`: use `isActiveCrew` for the Afloat count, rename stat label to `"Afloat"`, rename resource labels to `"Free Memory"` and `"Free Disk"`, remove the Asleep count. Verify `npx vitest run` passes.

## 6. Test coverage

- [x] 6.1 Add a test in `radar/web/test/app/fleet-table.test.tsx` asserting that a crew with `status: "launching"` appears under the Afloat heading, is absent from Other, and is counted in the page title. Update existing tests that reference old labels. Verify `npx vitest run` 268/268.

## Workflow follow-up

- Assimilate the change once the PR is reviewed and merged.
