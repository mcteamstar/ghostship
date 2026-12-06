# Design

## Context

Gateway integration already covers restoration, stale-credential refresh, ambiguous writes and unsupported steer. Auth tests already cover bearer lockout and reset. Podman CI explicitly executes its standalone scripts. Use these as the existing baseline.

## Goals / Non-Goals

Cover specific missing branches and two required service E2E paths. Retain the existing CI jobs and test entry points. Avoid rerunning equivalent cases in multiple layers.

## Decisions

1. Add branch-focused cases to the existing gateway integration tests and use the real client on a stub HTTP transport. Assert safe read recovery and no accidental restore when a probe succeeds. Test refusal classification separately from request recovery so the cases preserve unknown acceptance where a failed write cannot safely be replayed.
2. Add small tests around bearer configuration and security helpers using temporary managed secret files and capture handlers. Keep input and expected output synthetic. Redact registered secret values from both emitted audit lines and returned event dictionaries.
3. Add the Captain lifecycle and seeded-file cases to the isolated PR E2E stack established by TRN-381. Drive normal Transport calls through that stack. Give Captain state changes their own crew lifetime. Extend the fake ACP fixture so the file assertion depends on actual workspace bytes instead of a hardcoded answer.

## Risks / Trade-offs

- The E2E cases use the existing TRN-381 stack. The Python coverage work remains independent.
- Captain timing can make tests flaky. Assert externally visible states with bounded polling and use the existing cleanup path for fixture resources.

## Migration Plan

Keep existing jobs. Add the two cases to the isolated PR E2E job alongside its existing stack and fixtures.
