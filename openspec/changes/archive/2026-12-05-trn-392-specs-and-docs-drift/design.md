# Design

## Context

The release checkout already implements Radar credential refresh and routes dynamic Caddy dashboards to Transport on port 64057. Use the source, generated proxy configuration, and current Academy files as references when reconciling their prose.

## Goals / Non-Goals

Make the affected operator docs and specs agree with the shipped behavior. Preserve the existing runtime and metadata conventions.

## Decisions

1. Preserve existing requirement identifiers where they still describe the rule. Rename the stale read-only heading explicitly and reference the refresh contract. In the Caddy scenario, use the default configured upstream port and distinguish registration success from its nonfatal failure.
2. Preserve existing scenario coverage when tightening long requirements. Move secondary guarantees into explicit testable scenarios where the current scenarios do not cover them. Compare the merged result against the original guarantee list.
3. Read tool grants and aliases from their Academy definitions. Keep Playwright specific to Ghost among the three reviewed worker personas. Reconcile the documented source layout and integration test inventory with the files and CI entry points.

## Risks / Trade-offs

- Shortening a requirement can remove a condition. Check the new scenarios alongside the main requirement before assimilation, especially for authentication and scoped mailbox reads.
- Strict OpenSpec validation warns on the repository's Plane `ticket` metadata. Retain the convention and verify that the requirement-length warnings are addressed separately.
