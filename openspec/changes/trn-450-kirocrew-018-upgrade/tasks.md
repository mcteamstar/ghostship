# Tasks

## 1. Research and compatibility

- [x] 1.1 Diff the Codex boundary-patch target text between upstream v0.17.1 and v0.18.0 (sandbox floor, permission mode, preferred-mode documentation, known-limitations block) and record which blocks, if any, moved. Result: `ORIGINAL_PREFERRED_DOC` (preferred-mode comment) and `ORIGINAL_LIMITATION` (Codex notice block) moved. The tool-gate floor, the permission-mode documentation, the required `agent-full-access` mode, and the preferred-mode line still match once. The same check passes all six on v0.17.1.
- [ ] 1.2 Confirm the ghostship-facing gateway contracts on 0.18.0 source: `/api/spawn` (backend field, member slots), `/api/kas-login` routes, dashboard websocket handshake. Partial: the spawn request schema file is identical in both tags and has the `backend` field, and the `/api/spawn` handler gains a sender-note step (design D3). The `/api/kas-login` routes in `lts_signin_gateway.py` are unchanged apart from one comment. Not yet checked: the websocket handshake.
- [ ] 1.3 Confirm the config schema keys ghostship writes still exist and behave the same on 0.18.0 (`agent.subagent_max_turns` still retired, spawn `max_turns`, `agent.subagent_max_credits`, `subagent_timeout_secs`, `agent.tool_approval_timeout_secs` default). Partial: every key checked has a reader in both tags, and the schema default for `tool_approval_timeout_secs` is still 600. Not yet checked: runtime behavior. Gap: `orchestrator.max_plan_duration_seconds` (set to 14400 in `transport/lifecycle.py`) has no reader in 0.17.1 or 0.18.0, yet `openspec/specs/installation/spec.md` requires it. Decide whether to keep the key and the requirement.
- [ ] 1.4 Assess MCP activation semantics on 0.18.0: "Always allow" defaults for page-added servers and import-off behavior versus the academy-staged catalogue (`enabled: true` keys) and ghostship's disabled MCP backend sharing. Source facts so far: the release notes say page-added servers default to Always allow, and restored or imported servers arrive switched off. Ghostship sets `enabled: true` on its staged servers itself (`transport/academy.py:612`), so those rules probably do not apply. Confirm on a fresh kiro crew (task 5.1).
- [ ] 1.5 Decide background compaction for Kiro crews. Upstream scopes `session.background_compaction` (on by default; needs a model that reads ≥400k tokens and Auto-Compact ≥50%) to Kiro Agent dashboard chats, not cron chats. Claude and codex crews are outside that scope, so the qwen4 and M5 analysis does not apply to them. Record the adopt or disable decision and its credit evidence (task 5.8) in `dependencies.yaml` notes. Check the fixed 2 h background-command stop against `subagent_timeout_secs: 10800` (task 5.7).
- [ ] 1.6 Confirm the approval path for headless runs: what `approval_mode: auto` prompts for (the config does not define it), whether a ghostship spawn can reach a prompt at all, and what a sub-agent approval does when its 10 minute window expires.
- [ ] 1.7 Trace the sender-note step in `/api/spawn` and `/api/spawn/{id}/continue` (`dashboard/deny_override.py`, `note_asking`). Confirm owner-only calls return early, and check how ghostship's internal calls (`X-Session-Key`) resolve through `spawned_child_senders`.

## 2. Boundary patch and fixture

- [ ] 2.1 Required, since task 1.1 found two moved blocks: re-extract `ORIGINAL_PREFERRED_DOC` and `ORIGINAL_LIMITATION` from the v0.18.0 upstream source, update `crews/_base/admission/patch_codex_container_boundary.py` and rename/update the pinned fixture from the extracted text (never hand-typed). Leave the other four anchors unchanged
- [ ] 2.2 Run the boundary-patch unit test and the codex sandbox integration lane against the updated patch

## 3. Base-image pin bump (one commit, all surfaces)

- [ ] 3.1 Update the `KC_BASE_IMAGE` ARG default in `crews/_base/admission/Containerfile` to the 0.18.0 index digest, with the comment recording version, index digest, and verification date
- [ ] 3.2 Update the shipped configuration default in `bin/lib/install_main.py` / `bin/lib/yaml_config.py` to the same digest (build definition and config default stay in sync in the same change)
- [ ] 3.3 Update the `config/ghostship.yaml.example` auto-pin comment
- [ ] 3.4 Rewrite the `dependencies.yaml` KiroCrew record: 0.18.0 index + per-arch digests, label/KAS-pin verification evidence from task 4.2, the task 1.5 interaction decisions, and the rollback pointer to the 0.17.1 digest

## 4. Build and offline verification

- [ ] 4.1 Rebuild `localhost/base-admission:latest` and `localhost/spec-ops:latest` on the ghost-academy machine; the admission build passing proves the fail-closed patch check against 0.18.0 source
- [ ] 4.2 Inspect the built image: `org.opencontainers.image.version` / `.revision` labels report 0.18.0 and the upstream revision; the bundled KAS pin is still `0.66.179-node22.23.4`
- [ ] 4.3 Full unit suite plus the codex model-catalog and codex sandbox integration lanes pass

## 5. Deploy and smoke (deploys need explicit approval)

- [ ] 5.1 Deploy to corsair; fresh kiro crew completes an Identity Center sign-in through `/api/kas-login` (device flow) and one Kiro turn, with the academy-staged MCP servers active (task 1.4)
- [ ] 5.2 Fresh codex:supply crew completes a turn and a shell command runs without the nested bubblewrap sandbox; fresh claude crew completes a turn
- [ ] 5.3 Codex e2e suite green against corsair (`GHOSTSHIP_E2E_BACKEND=codex:supply bash scripts/run.sh --e2e`)
- [ ] 5.4 Deploy to carrier after explicit approval (adjutant submodule bump + `deploy.sh starport`); fresh-crew smoke there; existing carrier crews are left untouched and adopt the new image only when recreated
- [ ] 5.5 On corsair, run dispatch, steer, get, and continue against a ghostship spawn on 0.18.0. Include a spawn with a closed or unknown `parent_session`; it must not return 503 from the sender-note step (task 1.7)
- [ ] 5.6 Force an approval-gated tool call inside a spawned run. Record which window applies (30 s for an own chat, or 10 min for a sub-agent), how long the run waited, and what the user sees (task 1.6)
- [ ] 5.7 Run a background command that lasts longer than 2 hours in a fresh kiro crew. Record the stop notice and whether the task itself ends (task 1.5)
- [ ] 5.8 Run one long Kiro chat past the compaction threshold. Record whether background compaction ran and what it cost in credits (task 1.5)

## 6. Docs and ticket

- [ ] 6.1 Add the v0.18.0 CHANGELOG entry when the release is cut (base-image line in the established style, naming TRN-450)
- [ ] 6.2 Update TRN-450 with the verification evidence and close it when the change is assimilated

## Workflow follow-up

- `/assimilate` syncs both deltas into the main specs and archives the change
- Release PR into main + `v0.18.0` tag follow the user's release cadence (separate decision)
- Decide whether the `v0.18.0` tag waits for tasks 1 through 5. Task 6.1 puts the TRN-450 line under v0.18.0, so the plan assumes this change ships in that release
