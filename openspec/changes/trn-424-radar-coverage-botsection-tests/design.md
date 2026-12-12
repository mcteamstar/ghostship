# Design

## Context

`radar/web` uses Vitest but has no coverage instrumentation. `@vitest/coverage-v8`
is the standard Vitest coverage provider (uses V8's built-in coverage, no Babel
transform needed). Threshold: 90% lines / 85% branches — conservative enough to
not block development while catching large gaps. The CI `test` job already runs
`npm test`; coverage runs as a separate step after tests pass.

`BotsSection.openBot` navigates via `window.location.assign` (there is no
`navigate` prop on `BotsSection`; the `navigate` prop on `App` is only used for
the login redirect). Tests stub the global `location` object — jsdom's `Location`
methods are non-configurable — and assert on the `assign` calls and guard
behavior, so no real navigation happens.

## Decision

Add `@vitest/coverage-v8` (version-matched to `vitest`) as a dev dependency.
Configure thresholds in `vite.config.ts` under `test.coverage`. Stub the global
`location` in tests to verify `openBot` behavior without triggering real
navigation.
