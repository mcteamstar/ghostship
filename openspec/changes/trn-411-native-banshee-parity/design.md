# Design

## Context

Ghostship currently derives named roles from Academy configuration. The rc.5 trial showed that native creation requires a built-in worker followed by an ability setup step. Setting a member ID on its own left the Bot without a usable memory store.

## Goals / Non-Goals

Verify one native reviewer against the Academy baseline. Fleet-wide migration and production version changes are outside the pilot.

Academy defines the role and its managed abilities. KiroCrew owns the Bot and its standing thread. Ghostship owns crew and retained task lifecycle. Radar displays the reported state.

## Decisions

1. Use paired disposable crews on the same supported gateway build, backend, model and seeded revision. Use the current pinned build as the compatibility control if it lacks the required native behavior.
2. Use a separate, explicitly selected pilot provisioning path inside a disposable crew. Inventory effective prompts, skills, MCP tools, approvals, seeded workspace access, backend and credential profile in a Bot dashboard turn, a Ghostship retained run and its child worker. Check the recorded profile without exposing credential values. Compare required behavior on a neutral synthetic review with a known issue and expected evidence.
3. Persist the mapping under the Academy role, scoped to the crew instance. Record the native Bot ID, gateway member name and slug separately from the opaque thread key. Resolve the Bot through supported provisioning and identity lookup, corroborate the member and slug through the authenticated thread response, and bind the key under the current gateway context. If an ID cannot be corroborated, or identifiers or keys collide, defer pilot dispatch. Preserve the production enrollment check and reuse retained task IDs for execution. Reconciliation updates only Academy-managed fields.
4. Repeat provisioning, restart and cold wake. Keep the native store opt-in and test rollback with saved configuration and original DM binding together.

## Risks / Trade-offs

Native ability mapping may lack parity. Record the missing capability and keep the pilot isolated if it cannot be represented. Replacing the DM binding during rollback can orphan history.
