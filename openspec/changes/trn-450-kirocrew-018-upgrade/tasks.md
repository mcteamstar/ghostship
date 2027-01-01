# Tasks

## 1. Research and compatibility

- [ ] 1.1 Diff the Codex boundary-patch target text between upstream v0.17.1 and v0.18.0 (sandbox floor, permission mode, preferred-mode documentation, known-limitations block) and record which blocks, if any, moved
- [ ] 1.2 Confirm the ghostship-facing gateway contracts on 0.18.0 source: `/api/spawn` (backend field, member slots), `/api/kas-login` routes, dashboard websocket handshake
- [ ] 1.3 Confirm the config schema keys ghostship writes still exist and behave the same on 0.18.0 (`agent.subagent_max_turns` still retired, spawn `max_turns`, `agent.subagent_max_credits`, `subagent_timeout_secs`, `agent.tool_approval_timeout_secs` default)
- [ ] 1.4 Assess MCP activation semantics on 0.18.0: "Always allow" defaults for page-added servers and import-off behavior versus the academy-staged catalogue (`enabled: true` keys) and ghostship's disabled MCP backend sharing
- [ ] 1.5 Assess background long-chat summarization (on by default, ≥400k-token models, Auto-Compact ≥50%) for claude-backend crews aliasing to qwen4, and the fixed 2 h background-command cap versus `subagent_timeout_secs: 10800`; record the adopt/disable decisions and evidence in `dependencies.yaml` notes

## 2. Boundary patch and fixture

- [ ] 2.1 If task 1.1 found moved text: re-extract the expected blocks from the v0.18.0 upstream source, update `crews/_base/admission/patch_codex_container_boundary.py` and rename/update the pinned fixture from the extracted text (never hand-typed)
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

- [ ] 5.1 Deploy to corsair; fresh kiro crew completes an Identity Center sign-in through `/api/kas-login` (device flow) and one Kiro turn
- [ ] 5.2 Fresh codex:supply crew completes a turn and a shell command runs without the nested bubblewrap sandbox; fresh claude crew completes a turn
- [ ] 5.3 Codex e2e suite green against corsair (`GHOSTSHIP_E2E_BACKEND=codex:supply bash scripts/run.sh --e2e`)
- [ ] 5.4 Deploy to carrier after explicit approval (adjutant submodule bump + `deploy.sh starport`); fresh-crew smoke there; existing carrier crews are left untouched and adopt the new image only when recreated

## 6. Docs and ticket

- [ ] 6.1 Add the v0.18.0 CHANGELOG entry when the release is cut (base-image line in the established style, naming TRN-450)
- [ ] 6.2 Update TRN-450 with the verification evidence and close it when the change is assimilated

## Workflow follow-up

- `/assimilate` syncs both deltas into the main specs and archives the change
- Release PR into main + `v0.18.0` tag follow the user's release cadence (separate decision)
