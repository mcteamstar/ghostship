# Tasks

## 1. Read enrolled Bots

- [ ] 1.1 Define the per-crew roster payload from verified bindings and known deployments, including asleep, unavailable, and legacy names-only records.
- [ ] 1.2 Expose the read through Portal, Radar and Transport. Test authentication, crew isolation, missing dashboards and that the read does not wake, enroll or refresh credentials.

## 2. Show Bots in the crew inspector

- [ ] 2.1 Render readiness and existing thread links, including unused Bots, with independently labeled live status when supported.
- [ ] 2.2 Test the pinned gateway in a browser with an unused verified Banshee, an asleep crew and a crew without a dashboard. Exercise stop and dashboard port removal or reuse between rendering and navigation. Check fleet polling, Tasks and Mailbox remain usable.
