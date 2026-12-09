# Tasks

## 1. Verified enrollment

- [x] 1.1 Use the existing authenticated member-thread endpoint to capture and validate role, member, slug, and returned slot key. Capture the upstream Bot identity where available. Cover malformed and conflicting responses, including duplicate slot ownership.
- [x] 1.2 Reconcile per-crew bindings after launch, wake, and gateway restart. Keep `enrolled_agents` as the verified projection and make old names-only records reconcile before member routing. Cover partial failure and retry.
- [x] 1.3 Update single and batch dispatch and Captain to use verified parent keys. Exercise a nonstandard key, explicit headless routing, failed role handling, and Captain deferral. Preserve task ID based continuation, steering, cancellation, and pickup.

- [x] 1.4 Prevent superseded enrollment results from reaching dispatch. Cover a cookie change before publication, an old cached binding while recovery is in progress, and a member route changing before single, batch, or Captain admission. Preserve accepted task IDs and return a retryable reason when the current route is unverified.

## 2. Reviewer compatibility pilot

- [x] 2.1 Run disposable reviewer crews with the same Academy reviewer template, workspace fixture, and history-bearing task on 0.14.2 and 0.15.0-rc.5. Record the owner and public roster visibility, returned thread keys, and Bot IDs where available. Compare repeated enrollment, stop and wake, and gateway restart against the recorded identity, role capabilities, workspace marker, and thread history. Check owner and scoped roster visibility independently of the authenticated thread lookup.
- [x] 2.2 Exercise internal crew mail, child dispatch from the standing thread, task continuation and cancellation, and recovery from a failed enrollment. Exercise Captain and one existing scheduled run to check the transport lifecycle.
- [x] 2.3 Run an opt-in private-memory trial after continuity passes. Verify selected harness and workspace access, key changes, history isolation, repeat provisioning, and rollback to the original history. Leave default memory as the general configuration.
- [x] 2.4 On the prerelease, test scoped reads of one native Bot goal and report where the pilot is visible to the authorized reader. Record access boundaries, failure cases, and any improvement over crew mail. Record any unsupported capability and keep it out of production routing.
- [x] 2.5 Record both version results and the rollback evidence with the change. Gate wider rollout on passing continuity and task lifecycle checks.


### Local pilot evidence

- The isolated default-memory fixture returned the same `member-reviewer` slot
  across repeated enrollment and gateway restart on the installed arm64
  0.14.2-based crew image and upstream 0.15.0-rc.5. Unauthenticated roster
  requests were denied. These enrollment replies did not contain Bot IDs.
- Corsair on Ghostship `9d9f4333` completed a Codex Supply task through member dispatch before and after a cold wake. That smoke test covered inference and wake compatibility on the current crew image.
- The two-version fixture used an isolated network and synthetic role data. It did not
  exercise history-bearing turns, the Academy reviewer template, scheduled
  execution, private-memory rollback or native goal reads.

### Academy reviewer pilot

- An offline Academy Banshee fixture used the same deterministic ACP adapter and workspace marker on the current 0.14.2-based crew image and a disposable rc.5 image. Both runs retained `member-banshee`, the workspace marker, and a successful conversation turn across repeated enrollment, gateway restart, and container stop/start. KiroCrew's owner member list and public Bot API showed Banshee to the owner. Anonymous public roster requests returned HTTP 401. The thread replies omitted Bot IDs.
- Unmodified rc.5 refused the first conversation turn because its scratch directory seal failed with permission denied on rootless Podman. Applying Ghostship's existing descriptor-based seal patch to the disposable rc.5 image cleared that failure. The production pin remains 0.14.2.
- On the patched rc.5 fixture, the owner wrote a synthetic Banshee goal and read it via the Bot API. The anonymous request returned HTTP 401 and an unknown Bot returned HTTP 404. A synthetic grant omitted the legacy Banshee record from its roster and returned HTTP 404 for the goal. The native Bot control below establishes the supported delegated path.
- The gateway fixture uses an offline adapter. Corsair's full Ghostship lifecycle smoke below uses the live Kiro backend on the pinned stable image.

### Corsair dashboard smoke test

- Installed the TRN-383 working tree on Corsair with the pinned KiroCrew
  0.14.2 image. A new dashboard-enabled Kiro crew admitted a Banshee task
  through MCP and pickup returned its completed result.
- The Bots roster hid unused Bots by default. Searching for Banshee in the
  full roster exposed its thread. Banshee answered a review question sent
  through the dashboard. After reloading the thread, the answer was still
  visible and Banshee correctly summarized it in response to a follow-up.
- Banshee's dashboard thread spawned a Wraith child through KiroCrew and
  relayed its recommendation and child task ID (`0a304f3b665f4642`) in the
  same thread. After stopping the test container, normal MCP dispatch woke
  it and completed another task (`970f4f778e96f98c`). The dashboard still
  showed the child result, and Banshee recalled it in a new turn.


### Lifecycle and delegated access results

- On Corsair, a retained-task continuation and the Captain's Raven check-in
  completed. A one-shot Ghost schedule delivered the expected internal mail
  subject to Banshee. Dashboard Stop produced a stopped turn. Force-stop of a
  retained task also stopped it, but immediate resume returned HTTP 409
  (`conversation_busy`) and the cancelled run later returned HTTP 404
  (`conversation_gone`). A second forced cancellation also returned
  `conversation_gone` on resume. Ordinary continuation used a completed
  retained run with saved state. Wider rollout stays gated on these lifecycle
  limits. Failed enrollment and subsequent successful reconciliation are
  covered by the focused test with the unrelated role remaining routable.
- The legacy Academy record had no KiroCrew member identity. Adding the
  matching ID without provisioning its memory made rc.5 refuse the thread
  with `store_unavailable`. The native create endpoint also rejected direct
  use of the Academy agent template with `mate_template_unsupported`. Pilot
  native creation therefore used the built-in worker, independently of the
  Academy compatibility fixture.
- For the natively created Bot, a synthetic approved app grant saw the Bot
  in the roster on both versions. On patched rc.5, it read the goal and a
  seeded native report body. The out-of-scope grant omitted the Bot from its
  roster and received HTTP 404 for both reads. Anonymous reads returned HTTP
  401. On 0.14.2 the public goal read was unavailable (owner HTTP 404,
  scoped app HTTP 403). The native report read exposes a scoped, paginated
  report with optional content, while Ghostship mail delivered a direct
  crew handoff and Radar exposes its delivery metadata. Keep both native
  read surfaces experimental.
- A separate rc.5 native Bot received its own memory store and a
  memory-qualified thread key. Reopening and restarting the gateway
  retained that key and its seeded transcript. The offline Codex fixture
  still read the workspace marker, and reopening baseline Banshee recovered
  its original key and history.
- In a second disposable rc.5 trial, the same Academy Banshee moved from the
  default store to a native private store. Repeated provisioning returned the
  same store, and repeated thread enrollment returned the same
  memory-qualified key. The private thread excluded baseline history and
  read the seeded workspace marker with the same offline Codex adapter.
  Config-only rollback returned HTTP 409 (`member_binding_missing`).
  Restoring the original config and its saved DM binding while the gateway
  was stopped recovered Banshee's original key and transcript. Treat that
  pair as the rollback unit.
- Keep KiroCrew pinned to 0.14.2 and leave default memory and existing
  dispatch, scheduling, and mail in production. Full Ghostship lifecycle
  validation on rc.5, including force-stop recovery, is a rollout gate. The
  local regression suite passed with 2,333 passed and 4 skipped.
