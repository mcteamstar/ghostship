# Tasks

## 1. Verify the scoped report contract

- [ ] 1.1 Use the native identity proven by TRN-411. Confirm version support and issue a pilot-only read grant stored in Transport and bound to that crew instance and Bot.
- [ ] 1.2 Use a synthetic review report with findings, evidence and verdict. Verify owner, approved, outside-grant, expired or revoked, and cross-crew cases, including crew recreation under the same name and a gateway without report support. Verify goal text and body reads using only synthetic data in server-side tests.

## 2. Surface the native review in Radar

- [ ] 2.1 Extend the TRN-412 Bot detail with on-demand paginated report metadata and a link to the existing Bot dashboard. Test that Radar responses, logs and caches omit goal text and report bodies.
- [ ] 2.2 Verify empty, unsupported, denied and unavailable states, including stopped crews and a report removed between list and read. Compare report retrieval with the existing mail handoff and record the pilot result.
