# Tasks

## 1. Prepare the comparison

- [x] 1.1 Confirm supported provisioning and abilities for the test gateway. Record the versions, Academy baseline and version limitations.
- [x] 1.2 Seed paired crews with the same synthetic review fixture, commit, backend, model, required evidence and workspace checks.

## 2. Provision and verify the pilot

- [ ] 2.1 Provision the native Bot through a separate opt-in path and compare effective prompt, tools, approvals, seeded workspace, backend and credential profile across the dashboard turn, retained task and child worker.
- [ ] 2.2 Reconcile the crew-scoped role, Bot ID, gateway member name, slug and verified thread using retained-task routing. Verify distinct identifiers, rejection of ambiguous bindings and no changes to default enrollment. Exercise a repeated apply, operator-owned settings, cold wake and gateway restart.
- [ ] 2.3 Run both reviews and exercise incomplete verification and rollback. Restore the saved config and DM binding, verify history, and record the parity verdict and adoption constraints.


## Pilot evidence

- The paired disposable KiroCrew 0.15.0-rc.5 fixtures used the existing Ghostship scratch seal patch, an offline Codex ACP adapter and the same seeded commit `5a32ec0fb3ac1e33b59f8f10ac4dc4b80ce08a6b`. The Academy control read the marker and retained its thread and history through gateway restart.
- Native built-in-worker provisioning succeeded under the distinct `pilot-reviewer` identity. The worker-kit preview offered Banshee's prompt and shell settings before a backend pin, but that Bot's dashboard turn selected KAS instead of the configured fixture Codex backend. Setting the native Bot's per-Bot backend explicitly to Codex succeeded. With that pin in effect, previewing the Academy worker kit returned HTTP 409 with `template_policy_backend_unsupported` for `toolsSettings`.
- The pinned 0.14.2 image returned the same HTTP 409 when the native Bot was explicitly pinned to Codex. The Codex probes stopped before applying a degraded kit. Native Banshee capability parity, verified retained dispatch and child work, and rollback of the native pilot remain unverified. No change to production provisioning or the 0.14.2 pin is made by this experiment.
- **Kiro-backend probe (task 2.1, 2026-12-07):** Repeated the native provisioning sequence on a fresh kiro-backend crew (kiro-cli 2.37.1, kirocrew 0.14.2). The 409 did NOT reproduce. All four steps succeeded (HTTP 200): provision `pilot-reviewer` Bot, set per-Bot backend to kiro (`acp_backend=""`), preview banshee worker kit including `toolsSettings`, apply the kit. The preview response showed `toolsSettings.shell` as `change: added`. **Conclusion: `template_policy_backend_unsupported` on `toolsSettings` is Codex-specific.** Root cause: `applies_spec_policy(backend)` only returns True for `"kas"`. A kiro pin on a gateway with kiro-cli v3 resolves to `"kas"` at runtime (via `kiro_cli_listed_backend()`), so the policy fields are carried and no 409 fires. Codex resolves to `"claude"` → False → 409. Separate gap: worker-kit add does not copy the built-in `tools`/`allowedTools` names from the Academy spec; it carries only prompt, toolsSettings, mcpServers, skills, and resources. Full Academy parity for tool grants requires the Academy enrollment path, not kit add. Retained task and child worker comparison remain outstanding for task 2.1. Detailed findings at `openspec/changes/trn-411-native-banshee-parity/pilot-kiro-findings.md`.
