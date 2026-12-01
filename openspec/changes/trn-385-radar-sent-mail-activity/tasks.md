# Tasks

## 1. Aggregate retained crew mail

- [ ] 1.1 Add a bounded reader that scans headers across all eight crew mailboxes and returns each crew's retained unique sent-message total plus 60 one-minute delivery buckets; verify the reader's focused unit tests pass.
- [ ] 1.2 Cover duplicate Message-IDs across recipient mailboxes, Admiral exclusion, missing mailboxes, malformed metadata, one-hour boundaries, stopped crews, and archive-limit/read failures; verify `bash scripts/run.sh --unit` passes.

## 2. Add the protected activity API

- [ ] 2.1 Add `GET /internal/crews/mail-activity` with transport-token authentication and per-crew unavailable results; verify route tests cover auth, complete summaries, and partial fleet availability.
- [ ] 2.2 Add Radar's `GET /api/crews/mail-activity` proxy and safe failure response; verify `tests/unit/test_radar_server.py` covers transport-token forwarding and session-gated path behavior.
- [ ] 2.3 Document the endpoint, response shape, retained-total semantics, and one-minute refresh in `docs/radar.md`; verify the documented route and fields match the implementation.

## 3. Show activity in Radar

- [ ] 3.1 Add the activity response types, runtime guard, and independent 60-second polling lifecycle with last-good snapshot and freshness handling; verify frontend tests cover loading, refresh failure, recovery, and per-crew unavailability.
- [ ] 3.2 Replace fleet-level active-task counts with retained sent-mail totals, last-hour counts, and cumulative sparklines in List and Cards; verify component tests cover zero activity, populated buckets, and unavailable rows.
- [ ] 3.3 Keep the activity display accessible and usable at 360 CSS pixels; verify the sparkline has a text alternative and browser layout checks show no horizontal page scrolling.

## 4. Verify the integrated change

- [ ] 4.1 Run `bash scripts/run.sh --unit`, `cd radar/web && npm test && npm run typecheck && npm run build`, and `openspec validate trn-385-radar-sent-mail-activity --strict`; validation is complete, but posting the results to TRN-385 is deferred pending tracker access.
