# Tasks

## 1. Coverage instrumentation

- [ ] 1.1 Add `@vitest/coverage-v8` to `radar/web/package.json` dev dependencies.
  Add a `coverage` script: `"coverage": "vitest run --coverage"`. Configure
  coverage thresholds in `vite.config.ts` (90% lines, 85% branches suggested).
  Verify: `npm run coverage` from `radar/web` exits 0 and prints a coverage report.

- [ ] 1.2 Add a coverage step to the `test` job in `.github/workflows/test.yml`
  after `npm test`: run `npm run coverage` from `radar/web` and fail the job if
  thresholds aren't met.
  Verify: `npm run typecheck` passes; CI step name is "Radar UI coverage".

## 2. BotsSection openBot tests

- [ ] 2.1 In `radar/web/test/app/bots.test.tsx`, add tests for `openBot`:
  - **URL construction**: mock `navigate`, click "Open" on a bot, assert `navigate`
    was called with the correct URL containing `crew_id` and `bot_id`
  - **Stale-roster**: render with a bot present, trigger a fleet refresh that removes
    the bot, then click "Open"; assert the stale-roster notice is rendered
  - **Double-click guard**: click "Open" twice rapidly; assert `navigate` is called
    exactly once
  Verify: `npm test` passes with the new tests included.

## 3. Verification

- [ ] 3.1 Run `npm run coverage` from `radar/web` and confirm it passes the
  configured threshold with the new tests in place.

## Workflow follow-up

- Archive this change after verification.
