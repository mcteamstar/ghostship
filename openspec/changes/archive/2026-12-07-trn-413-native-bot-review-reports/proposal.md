# Proposal

## Why

Native Bot goals and reports can give operators a durable review result alongside internal mail handoffs. TRN-383 verified scoped reads for a native Bot on rc.5.

## What Changes

- Pilot read-only Banshee goal and report visibility with a per-crew delegated grant.
- Show native report metadata and a link to the existing Bot dashboard. Keep findings, evidence and verdict in the report body there.

## Capabilities

### New Capabilities

### Modified Capabilities

- `transport/radar` — Scoped reads of native Bot review data.
- `transport/radar-ui` — Native report discovery in the selected Bot detail.

## Impact

The Bot detail from TRN-412, Ghostship transport, KiroCrew preview reads and Academy review workflow.
