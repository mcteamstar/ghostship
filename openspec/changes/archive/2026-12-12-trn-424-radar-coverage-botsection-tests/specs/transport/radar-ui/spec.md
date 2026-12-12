# transport/radar-ui Delta Spec (TRN-424)

## ADDED Requirements

### Requirement: BotsSection openBot flow is tested

The BotsSection component's `openBot` behavior SHALL have automated behavior tests
covering URL construction, stale-roster handling, error paths, and the double-click
guard.

#### Scenario: openBot navigates to the correct URL
- **WHEN** the user clicks "Open" on a Bot entry
- **THEN** navigation is called with the crew dashboard URL carrying the Bot's
  slug as the `member` parameter and the crew id as the `gs_bot_crew` parameter

#### Scenario: openBot handles a stale-roster response
- **WHEN** the fleet refreshes between click and navigation and the Bot is no longer present
- **THEN** the stale-roster notice is shown without crashing

#### Scenario: Double-click guard prevents duplicate navigation
- **WHEN** the user clicks "Open" twice before the first resolves
- **THEN** only one navigation call is made

### Requirement: Radar UI coverage is enforced in CI

The Radar UI test suite SHALL report line coverage and fail CI when it falls below the
configured threshold.

#### Scenario: Coverage below threshold fails CI
- **WHEN** `npm run coverage` is run and line coverage is below 90%
- **THEN** the command exits non-zero
