# Tasks

## 1. Verified enrollment

- [x] 1.1 Use the existing authenticated member-thread endpoint to capture and validate role, member, slug, and returned slot key. Capture the upstream Bot identity where available. Cover malformed and conflicting responses, including duplicate slot ownership.
- [x] 1.2 Reconcile per-crew bindings after launch, wake, and gateway restart. Keep `enrolled_agents` as the verified projection and make old names-only records reconcile before member routing. Cover partial failure and retry.
- [x] 1.3 Update single and batch dispatch and Captain to use verified parent keys. Exercise a nonstandard key, explicit headless routing, failed role handling, and Captain deferral. Preserve task ID based continuation, steering, cancellation, and pickup.

- [ ] 1.4 Prevent superseded enrollment results from reaching dispatch. Cover a cookie change before publication, an old cached binding while recovery is in progress, and a member route changing before single, batch, or Captain admission. Preserve accepted task IDs and return a retryable reason when the current route is unverified.

## 2. Reviewer compatibility pilot

- [ ] 2.1 Run disposable reviewer crews with the same Academy reviewer template, workspace fixture, and history-bearing task on 0.14.2 and 0.15.0-rc.5. Record the owner and public roster visibility, returned thread keys, and Bot IDs where available. Compare repeated enrollment, stop and wake, and gateway restart against the recorded identity, role capabilities, workspace marker, and thread history. Check owner and scoped roster visibility independently of the authenticated thread lookup.
- [ ] 2.2 Exercise internal crew mail, child dispatch from the standing thread, task continuation and cancellation, and recovery from a failed enrollment. Exercise Captain and one existing scheduled run to check the transport lifecycle.
- [ ] 2.3 Run an opt-in private-memory trial after continuity passes. Verify selected harness and workspace access, key changes, history isolation, repeat provisioning, and rollback to the original history. Leave default memory as the general configuration.
- [ ] 2.4 On the prerelease, test scoped reads of one native Bot goal and report where the pilot is visible to the authorized reader. Record access boundaries, failure cases, and any improvement over crew mail. Record any unsupported capability and keep it out of production routing.
- [ ] 2.5 Record both version results and the rollback evidence with the change. Gate wider rollout on passing continuity and task lifecycle checks.


### Local pilot evidence

- The isolated default-memory fixture returned the same `member-reviewer` slot
  across repeated enrollment and gateway restart on the installed arm64
  0.14.2-based crew image and upstream 0.15.0-rc.5. Unauthenticated roster
  requests were denied. These enrollment replies did not contain Bot IDs.
- Corsair on Ghostship `9d9f4333` completed a Codex Supply task through member dispatch before and after a cold wake. That smoke test covered inference and wake compatibility on the current crew image.
- The two-version fixture used an isolated network and synthetic role data. It did not
  exercise history-bearing turns, the Academy reviewer template, scheduled
  execution, private-memory rollback or native goal reads.
