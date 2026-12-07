# Design

## Context

Installer checks sometimes assert copied logic or grep source. The production Transport installs test packages, and the Codex assertion can silently skip in CI.

## Goals / Non-Goals

Resolve the verified TRN-407 findings within the scope of exercise production installer and crew image paths in ci. Keep unrelated Indy findings in their own tickets.

## Decisions

Separate runtime and test dependency inputs and update local runner bootstrap and CI together. Drive production functions with stubs at external boundaries. Extend isolated E2E for representative live transport flows, and build the sandbox lane with Codex and fail if its required assertion cannot run. Collect installer coverage separately from deciding a threshold.

## Risks / Trade-offs

Verify the existing behavior at the affected boundary and keep unrelated callers compatible.
