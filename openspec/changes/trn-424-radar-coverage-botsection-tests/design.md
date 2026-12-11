# Design

## Context

`radar/web` uses Vitest but has no coverage instrumentation. `@vitest/coverage-v8`
is the standard Vitest coverage provider (uses V8's built-in coverage, no Babel
transform needed). Threshold: 90% lines / 85% branches — conservative enough to
not block development while catching large gaps. The CI `test` job already runs
`npm test`; coverage runs as a separate step after tests pass.

`BotsSection.openBot` (lines 94–120) calls a passed-in `navigate` prop. Tests mock
`navigate` and assert call arguments and guard behavior — no DOM navigation needed.

## Decision

Add `@vitest/coverage-v8` as a dev dependency. Configure thresholds in
`vite.config.ts` under `test.coverage`. Mock `navigate` in tests to verify
`openBot` behavior without triggering real navigation.
