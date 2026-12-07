# Design

## Context

TRN-383 established delegated goal and report reads on rc.5 for a natively provisioned Bot. The pinned stable gateway could list the Bot but lacked public goal reads. Report bodies can include review details.

## Goals / Non-Goals

Verify scoped reads of one Banshee goal and report. Radar displays report metadata and links to the native Bot dashboard. Goal text and report bodies remain on the native dashboard during this pilot. Production-wide rollout, report editing and replacement of mail are outside this change.

## Decisions

1. Build on TRN-411 native identity and TRN-412 Bot detail. Use the crew-local owner-approved grant limited to the pilot Bot and read scope. Keep the grant in Transport, scoped to the exact crew instance and verified Bot ID. Discard access when the crew instance or binding changes and honor revocation and expiry. The installation-level Portal session authorizes metadata visibility only for this pilot. Access to the body follows the existing Bot dashboard authorizations.
2. Fetch paginated report metadata on demand and project only supported metadata and the existing dashboard link into Radar. A title can contain review details, so expose a neutral label unless it is explicitly suitable for the Portal audience. Verify goal text and body reads in a server-side compatibility test using synthetic data. Keep content out of browser payloads, shared logs and caches. Use a small seeded review with findings, evidence and verdict. Use supported native report production or record that gap separately from read support.
3. Preserve mail for handoffs and compare whether the report makes evidence easier to retrieve. Use explicit unsupported, access unavailable and no-report states. A stopped crew stays stopped when viewed.

## Risks / Trade-offs

Preview APIs differ across versions. The pilot must fail closed across crew and grant boundaries and must not retry with owner credentials.
