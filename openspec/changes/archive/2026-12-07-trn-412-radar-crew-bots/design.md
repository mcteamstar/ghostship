# Design

## Context

Radar currently lists retained tasks and links to crew dashboards. The transport records verified bindings and has a legacy names-only registry format. KiroCrew can hide unused Bots from the default roster.

## Goals / Non-Goals

Make the existing Bot threads discoverable from the crew inspector. Bot editing, report reads and native provisioning are outside this change.

## Decisions

1. Add a per-crew read through the existing Portal, Radar and Transport boundary. Combine declared deployed role data, when known, with registry bindings. Distinguish verified, unverified and unavailable records without opening a thread, waking a crew, repairing enrollment or refreshing a gateway cookie. Treat a stopped, unhealthy or auth-refusing gateway as unavailable. Any optional status read uses a bounded, non-recovering request.
2. Supply optional native activity only when it is available and attributable to the same Bot. For sleeping crews label saved enrollment as last verified. For legacy records without proof present the known roles without inferred links.
3. Reuse the configured crew dashboard origin and verified, URL-encoded member slug for explicit navigation through the existing Portal route. Portal and Transport handle current dashboard allocation and normal wake at click time. A stopped or reallocated crew between render and click must follow that route's current checks. If the route is gone or reassigned, refresh the inspector and require a fresh click for the selected crew. Keep tasks and mailbox views available. Status enrichment can ship later if the pinned gateway lacks it.

## Risks / Trade-offs

Fleet polling must preserve inspector state. An upstream roster can omit Bots by policy or lack of activity, so it cannot establish or revoke enrollment. TRN-383 supplies the baseline. TRN-411 can proceed independently.
