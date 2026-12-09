# Design

## Context

Ghostship provisions named members from Academy config and opens their standing threads after gateway readiness. The gateway returns a member, slug, and slot key. KiroCrew 0.15 can include the memory store in the key. Its public roster filters by upstream Bot identity and caller access, so a missing public row does not prove that a standing member is absent.

Commit `9d9f4333` implemented registration and member routing. Corsair's live Codex Supply smoke test exercised member dispatch before and after a cold wake on the 0.14.2-based image. A disposable default-memory fixture returned the same `member-reviewer` slot after repeated enrollment and gateway restart on the 0.14.2-based image and 0.15.0-rc.5. The fixture had no history-bearing turns or Academy reviewer template. Neither thread reply included a Bot ID.

## Goals / Non-Goals

**Goals**

- Preserve the existing role template, workspace, identity, and thread history across gateway restart.
- Make enrollment failures visible and recoverable at the role level.
- Measure whether private memory or native report reads help a reviewer pilot.

**Non-Goals**

- Fleet-wide private-memory migration or a production KiroCrew upgrade.
- Switching to native Bot creation, Responses-based dispatch, or native scheduling.

## Decisions

1. **Reconcile on the existing gateway path.** Keep Academy as the source for managed role fields and use the installed gateway's authenticated thread endpoint to open or recover each existing role. Verify the returned member and slug against the requested role. Store its opaque slot key per crew, and record upstream identity when available and unambiguously attributable. Treat conflicting identity or duplicate slot ownership as a role-level failure. Keep the registry's `enrolled_agents` list as a projection of verified bindings. The fleet API has no enrollment field.
2. **Recover existing registry records in place.** Reconcile records that contain only legacy enrollment names on first routing use or wake. Invalidate bindings when the gateway restarts and publish the reconciled state before using it for routing. Currently the registry write checks the enrollment cookie, but the function still copies and returns a rejected binding to its caller. Routing also reads cached bindings before taking the recovery lock. Couple the binding used for spawn with the current crew and gateway authentication context. If that context changes during enrollment or before admission, reload or reconcile the current binding. Defer the spawn with a retryable reason if it remains unverified. A failed role remains retryable without blocking healthy roles. Implicit dispatch to a deployed role with failed verification returns a retryable error. Explicit headless dispatch and the fallback for roles outside the deployed member roster keep their existing semantics. Captain reuses the verified Raven binding and defers a new spawn when it is unavailable.
3. **Keep Bot identity separate from task execution.** The standing thread supplies the parent session to retained `/api/spawn` runs. The thread endpoint returns the Dashboard slot key, which is used under the `dashboard:` session namespace. Continue, steer, cancel, and pickup still address the task ID. KiroCrew's owner-only Responses API in rc.5 targets a Bot by name and creates a separate session for each request.
4. **Pilot on disposable crews.** Use one reviewer role from an existing Academy composition and the same seeded workspace and history-bearing task on 0.14.2 and rc.5. Record the thread key, optional Bot ID, owner and scoped roster visibility, and history evidence before and after enrollment, stop and wake, and gateway restart. Establish continuity and retained-task lifecycle with default memory first. Use a separate opt-in arm to test a private store and read native reports where supported. Preserve the baseline binding and data so rollback can verify the original history.

## Risks / Trade-offs

- Reapplying generated config can overwrite intentional Bot settings. Scope updates to managed fields and test repeated provisioning with the pilot override.
- Changing memory stores can change the canonical thread key or affect accessible history. Record both keys and test rollback before considering broader adoption.
- Reports can include workspace-sensitive material. Keep the experiment scoped to the pilot Bot and its authorized reader, and measure value against the existing mail workflow before adding a product surface.

Version references are pinned to [KiroCrew 0.14.2](https://github.com/kirodotdev/KiroCrew/releases/tag/v0.14.2) and [KiroCrew 0.15.0-rc.5](https://github.com/kirodotdev/KiroCrew/releases/tag/v0.15.0-rc.5). The prerelease defines [Bot goals and report reads](https://github.com/kirodotdev/KiroCrew/blob/v0.15.0-rc.5/docs/reference/crew-api/public-bots.md) and lists public schedule management as planned.
