# Tasks

## 1. Prepare the comparison

- [x] 1.1 Confirm supported provisioning and abilities for the test gateway. Record the versions, Academy baseline and version limitations.
- [x] 1.2 Seed paired crews with the same synthetic review fixture, commit, backend, model, required evidence and workspace checks.

## 2. Provision and verify the pilot

- [x] 2.1 Provision the native Bot through a separate opt-in path and compare effective prompt, tools, approvals, seeded workspace, backend and credential profile across the dashboard turn, retained task and child worker.
- [x] 2.2 Reconcile the crew-scoped role, Bot ID, gateway member name, slug and verified thread using retained-task routing. Verify distinct identifiers, rejection of ambiguous bindings and no changes to default enrollment. Exercise a repeated apply, operator-owned settings, cold wake and gateway restart.
- [x] 2.3 Run both reviews and exercise incomplete verification and rollback. Restore the saved config and DM binding, verify history, and record the parity verdict and adoption constraints.


## Pilot evidence

- The paired disposable KiroCrew 0.15.0-rc.5 fixtures used the existing Ghostship scratch seal patch, an offline Codex ACP adapter and the same seeded commit `5a32ec0fb3ac1e33b59f8f10ac4dc4b80ce08a6b`. The Academy control read the marker and retained its thread and history through gateway restart.
- Native built-in-worker provisioning succeeded under the distinct `pilot-reviewer` identity. The worker-kit preview offered Banshee's prompt and shell settings before a backend pin, but that Bot's dashboard turn selected KAS instead of the configured fixture Codex backend. Setting the native Bot's per-Bot backend explicitly to Codex succeeded. With that pin in effect, previewing the Academy worker kit returned HTTP 409 with `template_policy_backend_unsupported` for `toolsSettings`.
- The pinned 0.14.2 image returned the same HTTP 409 when the native Bot was explicitly pinned to Codex. The Codex probes stopped before applying a degraded kit. Native Banshee capability parity, verified retained dispatch and child work, and rollback of the native pilot remain unverified. No change to production provisioning or the 0.14.2 pin is made by this experiment.
- **Kiro-backend sessions 2.1–2.3 (2026-12-07):** Verdict: **Conditional Go.** Dashboard turns route correctly (`/api/chat agent=pilot-reviewer`). Banshee prompt and `toolsSettings.shell` apply, persist across cold wake and gateway restart, and rollback via mate file + re-apply is confirmed with thread history intact. Idempotent kit re-apply and operator-owned field preservation verified. Four confirmed gaps: (1) **spawn routing blocked** — `ghostship-spawn pilot-reviewer` returns HTTP 400 `agent_not_found`; native Bots are not in the spawn registry, so Raven-dispatched autonomous workflows must use Academy `banshee`; (2) **context window 200K vs 1M** — five-fold difference will constrain large-codebase reviews; (3) **`tools`/`allowedTools` not carried by kit-add** — must be set manually post-kit; (4) **no uniqueness guard on `kiro_agent`/slug** — operator must avoid collisions manually. No `DELETE` on worker-kit endpoint; rollback requires direct mate file manipulation. Verdict and full evidence at `openspec/changes/trn-411-native-banshee-parity/pilot-kiro-verdict.md` and `pilot-kiro-findings.md`.
