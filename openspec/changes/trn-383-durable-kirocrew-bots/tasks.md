# Tasks

## 1. Verified enrollment

- [ ] 1.1 Use the existing authenticated member-thread endpoint to capture and validate role, member, slug, and returned slot key. Capture the upstream Bot identity where available. Cover malformed and conflicting responses, including duplicate slot ownership.
- [ ] 1.2 Reconcile per-crew bindings after launch, wake, and gateway restart. Keep `enrolled_agents` as the verified projection and make old names-only records reconcile before member routing. Cover partial failure, retry, and stale binding invalidation.
- [ ] 1.3 Update single and batch dispatch and Captain to use verified parent keys. Exercise a nonstandard key, explicit headless routing, failed role handling, and Captain deferral. Preserve task ID based continuation, steering, cancellation, and pickup.

## 2. Reviewer compatibility pilot

- [ ] 2.1 Run disposable reviewer crews with the same Academy template and workspace fixture on 0.14.2 and 0.15.0-rc.5. Record the owner and public roster visibility, returned thread keys, and Bot IDs where available. Verify repeated enrollment, stop and wake, and gateway restart preserve identity, role capabilities, workspace, and history.
- [ ] 2.2 Exercise internal crew mail, child dispatch from the standing thread, task continuation and cancellation, and recovery from a failed enrollment. Exercise Captain and one existing scheduled run to check the transport lifecycle.
- [ ] 2.3 Run an opt-in private-memory trial after continuity passes. Verify selected harness and workspace access, key changes, history isolation, repeat provisioning, and rollback to the original history. Leave default memory as the general configuration.
- [ ] 2.4 On the prerelease, test scoped reads of one native Bot goal and report where the pilot is visible to the authorized reader. Record access boundaries, failure cases, and any improvement over crew mail. Record any unsupported capability and keep it out of production routing.
- [ ] 2.5 Record both version results and the rollback evidence with the change. Gate wider rollout on passing continuity and task lifecycle checks.
