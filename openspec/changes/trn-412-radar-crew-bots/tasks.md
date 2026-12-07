# Tasks

## 1. Read enrolled Bots

- [x] 1.1 Define the per-crew roster payload from verified bindings and known deployments, including asleep, unavailable, and legacy names-only records.
- [x] 1.2 Expose the read through Portal, Radar and Transport. Test authentication, crew isolation, missing dashboards and that the read does not wake, enroll or refresh credentials.

## 2. Show Bots in the crew inspector

- [x] 2.1 Render readiness and existing thread links, including unused Bots, with independently labeled live status when supported.
- [x] 2.2 Test the pinned gateway in a browser with an unused verified Banshee, an asleep crew and a crew without a dashboard. Exercise stop and dashboard port removal or reuse between rendering and navigation. Check fleet polling, Tasks and Mailbox remain usable.


## Verification

- Transport tests cover the registry-only roster projection and rejection of a reused dashboard before any wake. A guarded link to the original sleeping crew still uses normal wake.
- The local Radar browser check used fixture fleet and roster responses and opened the unused Banshee thread in a disposable pinned KiroCrew 0.14.2 gateway. It also exercised asleep and no-dashboard states and a dashboard removed between rendering and clicking. The live Corsair deployment was untouched.
- Local validation passed with 2,288 Python tests (4 skipped), 255 Radar tests, TypeScript checking and the production Radar build. The browser case used fixture transport responses. The transport's stale-port and normal-wake behavior was verified separately in tests.
