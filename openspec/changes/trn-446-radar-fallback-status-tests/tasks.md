# Tasks

## 1. Tests

- [x] 1.1 Add a fleet-table test: a crew with no `acp_backend` shows the "kiro" label in its row and its card (L12).
  Result: "shows the kiro fallback for a crew with no acp_backend, in the row and the card" in `radar/web/test/app/fleet-table.test.tsx`.
- [x] 1.2 Add a fleet-table test: a crew with `status: auth_required` shows that status text in its row (L13, D1).
  Result: "shows auth_required as the status text in the crew's row". The status renders through the generic badge path.

## 2. Verify

- [x] 2.1 Run the radar Vitest suite and record the counts in the change notes.
- [x] 2.2 Confirm that no source file changed unless the open question was decided.
  Result: no file under `radar/web/src/` changed. The open question (a distinct label or action for `auth_required`) stays open, per the design.

## Notes

- Radar Vitest suite: 26 files, 270 tests passed (`npx vitest run` in `radar/web`). The fleet-table file has 24 tests, including the two new ones.
- Radar typecheck (`npm run typecheck`): pass.
