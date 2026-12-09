# Design

## Context

`transport/tools.py` already returns memory on both the MCP and Radar fleet paths. Radar renders it in `FleetSummary.tsx`. The Podman client already implements `system_info()`; Corsair's live Podman server reports `store.graphRootAllocated` and `store.graphRootUsed` for its guest graph root.

## Goals / Non-Goals

Show disk headroom for the filesystem on which Podman creates crew storage. Keep current launch behavior and Radar polling. Reserved filesystem blocks, quota limits, or separately mounted image and volume stores can make the graph root estimate differ from the capacity for a specific write. Document that boundary. Disk-based admission and automatic pruning are out of scope.

## Decisions

- Read Podman server-side graph root counters through the existing connection. Compute the difference as a byte estimate after validating both values and their ordering. Treat missing or inconsistent counters as unavailable. Avoid probing a path inside the transport container that merely has the same name as the host's graph root.
- Use a shared, short-lived measurement policy for launch, MCP crews, and the internal Radar fleet response. Bound the probe timeout and avoid concurrent fleet polls stampeding the Podman API. Return null on probe failure and preserve existing response and error fields.
- Keep exact byte counts in the API. Render a single Free disk stat in the existing summary, including helpful units below one GiB and a visible unavailable state for older transports.

## Risks / Trade-offs

Graph root counters are an estimate of available capacity on that backing filesystem. Check the reported value against the relevant guest or host filesystem on Corsair and Carrier. Record differences caused by reserved blocks or storage layout so operators know what the stat represents.
