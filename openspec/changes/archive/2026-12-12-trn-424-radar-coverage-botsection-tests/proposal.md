# Proposal

## Why

The Radar UI test suite has no coverage instrumentation: `npm test` runs Vitest but
produces no coverage report, so coverage gaps are invisible in CI. `BotsSection`
(src/components/detail/BotsSection.tsx) is the weakest file at 61.5% statement
coverage — the entire `openBot` flow (lines 94–120) is untested: URL construction,
stale-roster handling, error paths, and the double-click guard. Without a threshold,
regressions in these paths pass silently.

## What Changes

- Add `@vitest/coverage-v8` to `radar/web` and configure a coverage threshold (90%
  lines) in `vite.config.ts`; add `npm run coverage` to the CI `test` job
- Write behavior tests for `BotsSection.openBot`: URL construction from `crew_id` +
  the bot's slug (`member` param), stale-roster notice when the opened bot is no longer in the fleet,
  error path when the gateway returns non-200, double-click guard (second click before
  first resolves does not launch a second navigation)

## Capabilities

### New Capabilities
_None._

### Modified Capabilities
- `transport/radar-ui` — coverage instrumentation and threshold are now part of the
  verified behavior contract for Radar's UI layer

## Impact

- `radar/web/package.json` — add `@vitest/coverage-v8` dev dependency
- `radar/web/vite.config.ts` — coverage configuration and thresholds
- `radar/web/test/app/bots.test.tsx` — new `openBot` behavior tests
- `.github/workflows/test.yml` — add coverage step to the `test` job
