# Design

## Context

Pickup starts timing after mailbox I/O and does not pass the remaining budget through downstream calls.

## Goals / Non-Goals

Resolve the verified TRN-403 findings within the scope of enforce pickup deadlines across gateway and mailbox calls. Keep unrelated Indy findings in their own tickets.

## Decisions

Set the deadline at the pickup boundary and pass remaining time to mailbox, Podman and gateway calls, including recovery waits. Keep wire response shape and Admiral-mail early return. Reuse existing recovery ownership instead of letting a timed-out waiter cancel the leader.

## Risks / Trade-offs

Verify the existing behavior at the affected boundary and keep unrelated callers compatible.
