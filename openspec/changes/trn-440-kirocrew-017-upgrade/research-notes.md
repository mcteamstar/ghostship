# TRN-440 step 1 — Upstream KiroCrew v0.17.0 research notes

- **Task:** TRN-440 step 1 (research only, planning-only standing order). Intent token `473c32ce-357a-4fd8-8e7b-591744640af5`.
- **Researcher:** Wraith, 2026-12-26 (UTC).
- **Repo under study:** `/home/kirocrew/workplace/kirocrew-workspace/repo` (Ghostship), branch `release/0.17.0`, tip `d4e7c6c1` ("Release 0.16.0"), KiroCrew pinned at 0.16.1 in `dependencies.yaml`.
- **Upstream:** github.com/kirodotdev/KiroCrew.

## 0. Publication status — v0.17.0 IS published

| Fact | Value | Source |
|---|---|---|
| Release | v0.17.0, **not** a prerelease | GitHub releases API |
| Published | 2026-12-24T22:01:37Z | releases API |
| Tag commit | `2cb0d6c6f8d4fd2a7778c3c68889987ccbc02137` (= v0.17.0-rc.8) | tags API |
| Image index digest (GHCR) | `sha256:178cf66651c14f1381f37137d2c3cb544fabbb9ba4ba4d7cefe135458481b0f4` | release asset `stable-publication.json` |
| Digest verified live | HTTP 200, OCI image index, linux/amd64 (`sha256:e57bbd3b…`) + linux/arm64 (`sha256:93cd9612…`) | ghcr.io anonymous manifest fetch |
| amd64 image labels | `org.opencontainers.image.version=0.17.0`, `org.opencontainers.image.revision=2cb0d6c6…`, built 2026-12-24T19:52Z | GHCR config blob |
| `dev.kirocrew.kiro-cli.version` label | **GONE** (was `2.37.1` on the 0.16.1 image `sha256:a7c5bc84…`) | GHCR config blob comparison |
| Compare v0.16.1...v0.17.0 | 3344 commits ahead; tags "diverged" (see §1) | compare API |
| Changelog | `CHANGELOG.md` section `[0.17.0]` (dated 2026-12-17, ~218 lines); no separate `[0.16.1]` section (hotfix tagged from the 0.16 release branch) | raw CHANGELOG.md @ v0.17.0 |
| Release notes body | ~125 KB, saved during research | releases API |
| Forward look | **v0.18.0-rc.1** (prerelease) published 2026-12-24T23:48Z | releases API |

Method: GitHub REST API (releases, tags, compare, contents, PRs), raw file fetches at both tags, release-asset sdists `kirocrew-0.16.1.tar.gz` / `kirocrew-0.17.0.tar.gz` extracted under `/tmp/trn440/` for whole-tree greps, GHCR manifest/config inspection, and running Ghostship's own `patch_sandbox_seal.py` against both tags' `mask_stages.py`.

## 1. Tag-lineage caveat (read this first)

`compare v0.16.1...v0.17.0` reports **diverged**: v0.17.0 is 3344 commits ahead but v0.16.1 carries **78 commits not in v0.17.0**. Those 78 are the 0.16.0/0.16.1 **release-branch backports** ("bring #NNNNN to 0.16.0" carry commits), not unique fixes. Spot-check of the three v0.16.1 hotfix originals (the ones `dependencies.yaml` credits 0.16.1 for):

| v0.16.1 hotfix | Original PR | Merge commit | In v0.17.0? |
|---|---|---|---|
| git panel submodule content-filter bypass | #54500 | `fe96847f37d0` | YES (ancestor; compare status "behind", ahead 0) |
| browser tool SSRF hardening (worker DNS check) | #53448 | `911d581fec72` | YES (ancestor) |
| MCP OAuth sign-in on KAS (owner-prefixed MCP grant keys) | #55019 | `50b420a9eb6e` | YES (ancestor) |

**Conclusion:** upgrading 0.16.1 → 0.17.0 does not lose the 0.16.1 hotfixes. The "diverged" status is an artifact of the cherry-pick release workflow.

## 2. (a) Breaking changes in v0.17.0

### B1. kiro-cli is removed — every Kiro Agent chat runs on Crew's own KAS engine
Release notes: "Kiro Crew no longer installs or uses kiro-cli." Dockerfile: "The image carries no kiro-cli." The kiro-cli install step (pinned `packaging/kiro-cli-version`, sha256-verified, `/usr/local/bin/kiro-cli*`) is deleted; the `dev.kirocrew.kiro-cli.version` OCI label is deleted; `ARG KIRO_CLI_VERSION` is deleted. Sign-in moves to Settings > Kiro account or `kirocrew kas login`; a Kiro API key can be saved and optionally preferred (`agent.kas_api_key_first`, new). KAS engine bundle is now **staged in the image by default** (`ARG BUNDLE_KAS=1`, was 0; ~+370 MB per pull), pinned by `src/kiro_crew/acp/kas_pin.py`: `KAS_PIN_VERSION = "0.66.179-node22.23.4"`, manifest sha256 `be7c4397ee8f75d5681267ab921f2cffb3951756b6aa67b89beb4ff128faf702`. `agent.kas_bundle` is **ignored** — `kas_spawn_takes_bundle()` always returns True; every KAS spawn runs Crew's own engine. `agent.acp_backend` default remains `kas` (unchanged from 0.16.1). Legacy selectors remain registered: `'kiro'` still nominally "selects kiro-cli" in help text, but nothing in the image provides it.

### B2. `agent.subagent_max_turns` RETIRED (removed from schema)
`config/resolution.py` lists it in `_SECTION_KEYS_RETIRED` for the `agent` section: "A run is bounded by its own spawn `max_turns`, the credit budget (`subagent_max_credits`) and the optional deadline (`subagent_timeout_secs`), so nothing reads it." Load-time warns once if the value differs from written defaults (0/100/1000) and is not operator-acknowledged; dropped on save. Not a hard failure — the key is ignored, not rejected. Also: `POST /api/spawn` no longer clamps `max_turns` at 1000 (clamp removed in `dashboard/messaging_api/spawn.py`); `DEFAULT_SUBAGENT_MAX_TURNS = 0` (no limit).

### B3. New sub-agent credit budget — default ON at 5000 credits
`agent.subagent_max_credits` (new; default `5000.0`): "the spend at which a run is stopped with its partial result kept, the one bound on a run with no turn or time limit. 0 is off." Release notes: "a sub-agent run has no turn or time limit by default, and `agent.subagent_max_credits` (5000) stops a run that spends too much." This is a **new default cap on every long Ghostship sub-agent run** (see §4.3).

### B4. Codex permission mode handling changed
`ACP_BACKEND_PERMISSION_CONFIG[CODEX] = ("mode", "read-only")` — Crew writes `read-only` at codex session start. The preferred `external-sandbox` mode is written **only** when the new key `agent.codex_external_sandbox` is JSON `true` (default off/absent) **and** the adapter offers it — and no codex-acp release offers it yet (agentclientprotocol/codex-acp#732 unmerged; Ghostship pins `@agentclientprotocol/codex-acp@2.13.0`). New known-limitation `codex_shell_in_crew_sandbox`: shell commands cannot run inside Codex's own sandbox within Crew; Codex asks to leave its sandbox and Crew's gate answers per chat policy; the notice says "avoid Trust mode in codex chats". Note: `INITIAL_AGENT_MODE` (which Ghostship injects for codex crews) has **no consumer in either the 0.16.1 or the 0.17.0 source tree** — it was already dead in 0.16.1, so this is a re-verification item, not a 0.17.0 regression.

### B5. Config keys removed (full list, by baseline path diff)
- `agent.subagent_max_turns` (see B2)
- `agents.*.dynamic_capabilities`
- `dashboard.feature_previews.dashboard_stale_fields`, `dashboard.feature_previews.dashboard_stale_wake`, `dashboard.feature_previews.worker_grill` (also retired map entries: `layout_harness`, `kas_background_jobs` — "graduated; KAS background jobs are always on")
Retired-with-rename spellings preserved by loader: `agent.dangerouslySkipPermissions`, `agent.yolo` (canonical `agent.dangerously_skip_permissions` — what Ghostship writes — unchanged), `knowledge.auto_ingest_doc_links` → `auto_add_documents`.

### B6. Deny rules ship off; approval model reshaped (behaviour, borderline breaking for unattended runs)
Built-in denied-command rules now ship **off** (org-pinned and user-added rules still apply; recursive force-delete of / or ~ always refused). Approval modes: Normal / Reads / Approve for me / Trust per chat; `Settings > Chat > Sessions > Default Approval Mode`; YOLO moved to Settings > Security. "Scheduled and other unattended runs keep their own approval policy and log the command." `agent.approval_mode` default remains `'auto'`. New org key `deny_rule_min_stop` (security policy).

### B7. Claude Code project-settings consent gate (new module)
`agent_sdk/claude_project_settings_gate.py` (absent in 0.16.1, present in 0.17.0): a cloned repo's `.claude/settings.json` / `.claude/settings.local.json` load **only after an owner "yes" per folder** (digest-bound, like the pre-existing KAS folder-hooks consent). Until consent, the session's `settingSources` omits those tiers — held files lose their `permissions.allow` grants, keep their `deny`/`ask`. Files that only set `$schema`/`deny`/`ask` load without asking. User-level settings untouched. Headless crews have no owner to consent.

## 3. (b) Behaviour changes that affect Ghostship

### 3.1 kiro sign-in readiness signal changes semantics (HIGH — breaks the dispatch guard)
`GET /api/kiro-prerequisite` still exists (`lts_signin_gateway.py`, `dashboard/handlers/kiro_prerequisite.py`), but:
- `authenticated` "stays kiro-cli's own answer" — with no kiro-cli in the image, the probe cannot see KAS sign-in. Handler comment: "A workload host's chat runs on KAS with its JWT-SVID, which kiro-cli's probe cannot see."
- New snapshot fields: `kiro_cli_offered` (False), `kiro_cli_unused`, `kas_bundle_route` (True when `agent.acp_backend == "kas"`), plus `ready` is forced True for workload hosts when `workload_turns_ready()`.
- Non-owner responses hardcode `authenticated: False` and redact host state.

Ghostship's `transport/kiro_signin.py:89-92` gates dispatch on `prereq.get("authenticated")` — against a 0.17.0 crew this is expected to read False permanently → `dispatch_guard` would refuse every kiro-backend dispatch with `not_authenticated`. The guard must move to a KAS-aware signal (`ready`, `kas_bundle_route`, or a spawn probe). Ghostship's `_AUTH_FAILURE_MARKERS` ("No profile selected", "Auth refresh callback failed", "KAS managed MCP readiness timed out", "kiro_prerequisite_required") still look current.

### 3.2 kiro credential injection paths are stale (HIGH for IdC/SSO crews)
- Ghostship injects **kiro-cli auth rows** into the kiro-cli SQLite DB (`transport/container_scripts/inject_auth.py`, `read_auth.py`, seeded by `crews/_base/graduation/seed_kiro_db.py` — verified against v0.15.0 images, "unchanged from v0.14.3"). The 0.17.0 image has no kiro-cli and no such runtime DB; the seed's premise ("If a later image changes the initialized migration sequence or schema, update this seed") is triggered by removal.
- KAS engine auth comes from Crew's own auth seam (`kiro_crew/auth/bridge.py`, `KasAuthProvider`, gateway vault under the data home), fed by `kirocrew kas login` (sign-in) or `KIRO_API_KEY` when `agent.kas_api_key_sign_in` is on (**default true**, unchanged).
- Ghostship's api-key path (`transport/tools.py:1141` injects `KIRO_API_KEY` env for `backend == "kiro"`, method api-key) should still work: the 0.17.0 entrypoint persists `KIRO_API_KEY` into the data-home `.env` and the engine uses it. New wrinkle: `agent.kas_api_key_first` — "a stored sign-in first unless `agent.kas_api_key_first`" — so a crew home carrying an old stored KAS sign-in would take precedence over the injected API key unless the new key is set true.
- Ghostship's IAM Identity Center / SSO flow (`transport/login.py` — "kiro-cli to fetch the account's Kiro profiles and write the selected one") has no 0.17.0 equivalent in the image; that path needs rework or retirement.
- Entrypoint additions: `BITBUCKET_ACCESS_TOKEN`, `POD_KIRO_API_KEY` join the persist-then-unset `CRED_KEYS`; `_KIROCREW_LAUNCH_CRED_KEYS` exported ("Settings must not replace a key the container launch owns"); KAS-key verdict notes at boot ("key off", "key pending base", etc.). Gateway launch behavior (`${1:-gateway}`) and first-run `config.json` seeding (`agent.sandbox=auto` ± `sandbox_allow_unsandboxed_exec`) are unchanged — Ghostship's launch flow stays compatible.

### 3.3 Sub-agent bounding changes (MEDIUM)
- The 200-turn cap Ghostship writes (`transport/lifecycle.py:1315`, hardcoded `_SUBAGENT_MAX_TURNS = 200` at `lifecycle.py:261`, mirrored `transport/server.py:434`) becomes dead on 0.17.0 (B2). Effective bounds become: Ghostship's `subagent_timeout_secs` (`GA_SUBAGENT_TIMEOUT_SECS`, default 3600 — still live) **plus the new 5000-credit budget** (B3). Long SDD runs (Spectre→Ghost→Banshee→Reaper, `orchestrator.max_plan_duration_seconds=14400`) can now be stopped mid-run with partial results at 5000 credits. Implementers should set `agent.subagent_max_credits` explicitly (0 = off, or a raised value) — a policy decision, flagged not made here.
- New health notices: "the parent chat gets a notice when a sub-agent stalls or runs longer than one hour" (`agent.subagent_stall_idle_secs` default 120). Expect noise in parent sessions on long runs.
- `agent.role_models` / `agent.role_efforts` (per-kind sub-agent model/effort: `subagent_coding|research|writing|review`, all empty by default) — new tuning surface, unchanged defaults.
- Background tasks: "A long tool call in a personal Kiro Agent chat moves to a background job and the chat replies when the job ends, while Bot chats keep their tool calls in the foreground." `agent.kas_auto_background` / Auto background switch under Settings > Chat > Advanced. Ghostship dispatches via `/api/spawn` sub-agent runs rather than personal chats, so expected non-impact — confirm in smoke.

### 3.4 `hooks.auto_approve_subagent_spawn` still works (no action)
0.17.0 admission ladder (`subagent_manager/admission/start_rungs.py`): yolo → `approval_mode_auto` → `parent_trusted` → `tool_calls_gated` (= `hooks.auto_approve_subagent_spawn` true) → person/refusal. Ghostship's 0.15.0-era workaround (`transport/lifecycle.py:1413`) remains valid. New opt-in `hooks.fail_closed_unattended` (default false) marks two more turn types unattended — consider only if headless posture hardening is wanted.

### 3.5 Sandbox seal patch: anchors still match (NO action — verified)
See §4.1 for the full verification. The TRN-312/TRN-396/TRN-431 descriptor-based seal patch applies cleanly to v0.17.0's `mask_stages.py`.

### 3.6 Codex crews need re-verification (MEDIUM)
With B4: codex sessions get `mode=read-only` written by Crew; `external-sandbox` unavailable until codex-acp#732 ships (Ghostship pins 2.13.0); the known-limitation notice fires in codex chats. Ghostship runs codex with `sandbox: "off"` + `sandbox_allow_unsandboxed_exec: true` (`transport/lifecycle.py:1358-1359`) and `INITIAL_AGENT_MODE=agent-full-access` (dead env in both versions). Whether codex tool calls flow headless through Crew's approval gate under `dangerously_skip_permissions: true` on 0.17.0 is unverified — smoke-test item. The `agent.codex_external_sandbox` key is the future lever once an adapter offers `external-sandbox`.

### 3.7 Claude crews: project-level `.claude` settings held (MEDIUM)
Per B7: any Ghostship claude crew relying on a **workspace repo's** `.claude/settings.json` hooks/allow-list will not load them without owner consent (none in headless). User-level `~/.claude/settings.json` (what `install.sh` seeds for Claude supply-model routing) is untouched. `crews/spec-ops/toolchains/claude.sh` + `claude-managed-settings.json` unaffected (user-level).

### 3.8 Image size / pull cost (LOW)
KAS bundle staged by default: ~+370 MB per image pull (Dockerfile comment). `dependencies.yaml` version policy is an immutable GHCR digest pin — the new digest is verified present (§0). Base OS unchanged: AL2023 pinned at `public.ecr.aws/amazonlinux/amazonlinux:2023@sha256:5c38fd85b00ce8c094315d9b71f671f880052314a22bd25f1a027821bf61d9d7` in both tags' Dockerfiles; tini 0.19.0 unchanged; user `kirocrew` uid 1000 unchanged; `KIROCREW_BUNDLED_KAS_DIR=/usr/local/share/kirocrew/kas` env present in both (0.16.1: empty dir, BUNDLE_KAS=0; 0.17.0: populated).

### 3.9 Misc behaviour notes
- "Kiro Crew refuses an agent plugin that declares hooks" (org/app surface; Ghostship stages no KiroCrew apps — no impact per current policy).
- "every third-party MCP backend starts without the gateway's credentials" — Ghostship keeps `mcp_gateway.enabled: false` and Playwright direct; no impact expected.
- Update overnight off by default (desktop concern; Ghostship sets `auto_update: false` anyway).
- New Crew API routes are additive: `POST /v1/crew/bots/{bot_id}/wake` (Idempotency-Key), `POST /v1/crew/knowledge/search`, `/v1/crew/workflows/runs`, `POST /v1/files`, `POST /v1/crew/notifications`, chat-follow/event-stream for owner apps, `@aws/kiro-crew-ui` React package, `kiro-crew` Rust crate. Ghostship uses none today.
- Dashboard owner-check hardening on `POST /v1/chat/completions` and channel-settings writes (0.16 backports) — Ghostship doesn't use those routes.
- `kirocrew` CLI additions: `trace list`, `chat --headless --detach`, `cron list --json`, `grants`, `usage models`, `cron add --approval-mode`, `config set --local`.
- New config keys of interest: `browser.windows.max_open`, `browser.windows.idle_minutes` (window-per-chat browser), `computer_use.*` (built-in Linux driver; `"driver": "upstream"` in `computer_use.json` selects the old driver), `cron.max_workers` (default 4), `discord.owner_id`, `slack.transport: relay`, `power.low_battery_pct`, `files.diff_cache_max_bytes`, `pods.sign_in`, `pods.host_login_allowed`, `agent.resource_critical_pct`/`resource_pressure_pct` (distinct from Ghostship's existing `*_gb` keys), `agent.strands_providers`, `agent.kas_api_key_first`, `agent.kas_auto_background`, `dashboard.import_agent_files`, `dashboard.schedule_enabled`, many `dashboard.feature_previews.*` (ask_kiro_crew, automations, background_compaction, bot_messaging, crew_api_data, installed_app_crew_api, mcp_events, slack_v2).

## 4. Focus areas — detailed findings

### 4.1 Sandbox seal patch anchor (`patch_sandbox_seal.py`, upstream #48347)
Upstream PR **#48347** "fix(sandbox): launch when a sealed or masked path name is not utf-8" (merged 2026-12-07T06:44:34Z, merge commit `150f0d08f09d`) introduced `_path_bytes`/`_path_text` (UTF-8 + surrogateescape) in `pinned_mounts.py` and replaced every strict `str.encode()` in the launcher parts — the `f.encode()` → `_path_bytes(f)` change. It is an ancestor of both v0.16.1 and v0.17.0 (Ghostship already adapted the anchor for 0.16.x per TRN-431).

Verification performed against raw files at both tags (`src/kiro_crew/sandbox_launcher_parts/mask_stages.py`, 1474 lines @ v0.16.1 → 1797 @ v0.17.0):
1. Ran Ghostship's `patch()` from `crews/spec-ops/patch_sandbox_seal.py` against both files: **both anchors (`ORIGINAL` signing-key seal, `ORIGINAL_DIRECTORY` directory seal) match exactly once each; patch applies on v0.17.0** (74424→76114 bytes on 0.16.1; 89720→91410 on 0.17.0).
2. Patched v0.17.0 output **compiles** (`py_compile`).
3. Every name the REPLACEMENT blocks reference still exists: `_plat` (facade `sandbox_launcher_program.py:52` `import platform as _plat`, both tags), `_verify_masked_name`, `launch.masked_names`, `launch.libc`, and the module's own `ctypes`/`os`/`sys` imports; `_path_bytes`/`_mount_or_die`/`_locked_mount_flags` still imported from `pinned_mounts`.
4. Renderer mechanics unchanged: `kiro_crew/sandbox_launcher.py` still splices the four parts by marker lines at import-once time (`_PARTS`, `_PART_MARKER`, `_BODY_MARKER`, `_END_MARKER`, plan placeholder); the patch text contains no marker strings, so assembly integrity holds. The patch is applied at image build (`crews/spec-ops/Containerfile:69-70`) and the program is read once at gateway import — ordering is safe.
5. `pinned_mounts.py` diff 0.16.1→0.17.0 is small and additive: new `_denied_by_nondumpable` import and a clearer BLOCKED message when Kiro Crew was started inside another tool's sandbox (`_refuse(exc)` instead of `_refuse("%s" % exc)`); `_pin_mount_path` signature unchanged.
6. v0.17.0 `mask_stages.py` changes are **additive around the seals**: new `_exposed_parents_below` (stand-in parent dirs for exposed copies), `_mask_bus_sockets` (session-bus socket masking, `launch.bus_sockets`), `find_system_ssh_includes`/`stand_in_system_ssh_includes`/`_ssh_include_warning` (root-owned `/etc/ssh` include stand-ins, new `_ssh_config_words` helper), new `_ssh_config_loadable`-era plumbing. Neither seal block moved; the directory seal remains at the same code with the same message strings.

**Verdict:** no code change needed for the anchor; the seal patch is 0.17.0-compatible as-is. Re-run the TRN-431 rootless-Podman SELinux smoke on a 0.17.0-based image because new mount stages (bus sockets, ssh-include stand-ins) add mounts the old smoke never saw — note Ghostship crews run `agent.sandbox: "off"`, so the launcher path only matters where a sandbox is actually engaged.

### 4.2 Crew base image
- New pin candidate: `ghcr.io/kirodotdev/kirocrew@sha256:178cf66651c14f1381f37137d2c3cb544fabbb9ba4ba4d7cefe135458481b0f4` (verified live, multi-arch index, §0). `stable-publication.json` shape identical to the 0.16.1 one (`promote_mode: "false"` on both — same class of artifact Ghostship pins today).
- Current pin declarations to update on upgrade (the four `dependencies.yaml` declarations): `crews/_base/admission/Containerfile:67` (`ARG KC_BASE_IMAGE` default), `transport/config.py:362` (`kc_base_image` default) + `:587` (`KC_BASE_IMAGE` env override), `config/ghostship.yaml.example:294` (`kc_base_image:`), `bin/lib/install_main.py:415,755-756` (build-arg passthrough).
- Label-based verification in `dependencies.yaml` ("Both architecture images label the bundled Kiro CLI as 2.37.1") is **dead** — the kiro-cli label no longer exists; replace with `org.opencontainers.image.version`/`revision` checks plus a KAS-pin check (`acp/kas_pin.py` version/manifest sha256) if engine provenance matters.
- `crews/spec-ops/Containerfile:51` comment "kiro is bundled in the base image and never listed" is stale (kiro-cli gone); the `AGENT_TOOLCHAINS` mechanism itself is unaffected (only claude/codex toolchains exist).
- `crews/_base/graduation/seed_kiro_db.py` + its Containerfile step: seeds the kiro-cli SQLite DB; premise invalidated by B1 (see §3.2). `crews/_base/admission/Containerfile:63` carries the matching "MUST" note.
- Ghostship's e2e/warm-up and `transport/podman.py` flows talk to the gateway over HTTP with the owner token — no image-layout change affects them; `KIROCREW_BUNDLED_KAS_DIR` env already present in both images.

### 4.3 ACP / gateway API
- Routes Ghostship uses all survive: `POST /api/spawn` (+ `/api/spawn/{id}`, `/continue`, `/stop-all`), `GET/POST /api/crons`, `DELETE /api/crons/{id}`, `GET /api/kiro-prerequisite`. Registration confirmed in `dashboard/server_runtime/mcp_routes.py` at v0.17.0.
- `POST /api/spawn` diff (257 changed lines in `dashboard/messaging_api/spawn.py`): `max_turns` 1000-clamp removed; new optional `task_kind` body field (default `""`); approval-mode resolution reworked (`_granted_approval_mode` gains withheld/app-token awareness; "dropped; this never refuses a spawn" for the named-elsewhere path); model-refusal call reshaped. Ghostship's spawn bodies (`transport/captain_engine.py:318`, `transport/crew_gateway.py:297-336`) send none of the changed fields — contract-compatible.
- Token auth (`dashboard/token_auth.py`, 17 lines): unattested TCP-session keys now tracked on the request (`unattested_session_key`), app-token route regex tightened to `fullmatch`, embed-decision helpers added. No change to the owner-token gate Ghostship uses.
- `GET /api/kiro-prerequisite`: semantics change per §3.1 — this is the ACP-area item that actually bites Ghostship.
- KAS engine wiring: `agent_sdk/kas_bundle.py` (`kas_bundle_route()` = `agent.acp_backend == "kas"`), `acp/kas_pin.py` (engine pin), `acp/kas_bundle.installed_bundle` (home-volume engine for the same pin takes precedence over the baked copy), `auth/bridge.py` (engine auth seam). `KIROCREW_KAS_VERSION` env overrides the engine version for developer testing — "read from the gateway's own environment, never from config".
- Failover: `agent.acp_failover` (opt-in, off by default) can hop a sub-agent to another backend on `backend_not_installed`/`backend_restart_required` — relevant if kiro-cli-shaped refusals ever appear; chain members spelled as spawn_run spells them.

### 4.4 Config keys
- Ghostship-written keys checked against the v0.17.0 `config-baseline.json`: **all survive except `agent.subagent_max_turns`** (removed — B2). Survivors: `agent.dangerously_skip_permissions`, `agent.sandbox` (default `auto`), `agent.sandbox_allow_unsandboxed_exec`, `agent.model`, `agent.reasoning_effort`, `agent.default_agent`, `agent.acp_backend` (claude/codex values unchanged), `agent.spawn_min_memory_gb`, `agent.resource_pressure_gb`, `agent.resource_critical_gb`, `agent.subagent_timeout_secs`, `session.eager_spawn/timeout_secs/watchdog_rss_max_mb`, `mcp_gateway.enabled`/`stub_overrides`, `stt.enabled`, `telemetry.beacon_enabled`, `auto_update`. (`orchestrator.max_plan_duration_seconds` and the inner legacy `agent.agent` harness string are absent from both baselines — pre-existing, unchanged, not 0.17.0 regressions.)
- Baseline diff totals: 61 added paths, 5 removed paths (§2 B5). Removed also: `agents.*.dynamic_capabilities`, three `dashboard.feature_previews.*` entries.
- Notable additions for Ghostship: `agent.subagent_max_credits` (5000), `agent.codex_external_sandbox` (false), `agent.kas_api_key_first`, `agent.kas_auto_background`, `agent.subagent_stall_idle_secs` (120), `hooks.fail_closed_unattended` (false), `browser.windows.*`, `cron.max_workers` (4), `discord.owner_id`, `slack.transport`, `computer_use.*`, `power.low_battery_pct`, `capabilities.bot_share`, `deny_rule_min_stop`, `agent.strands_providers`, `agent.role_models`/`role_efforts` (present in 0.16.1 baseline too — pre-existing).
- `agent.kas_api_key_sign_in`: present with default **true** in BOTH baselines — not new; the 0.17.0 entrypoint merely starts acting on it visibly (verdict notes).
- Rename preservation: `dangerouslySkipPermissions`/`yolo` spellings still read (canonical snake_case is what Ghostship writes).

## 5. (c) Ghostship files each change touches

| Upstream change | Ghostship files | Nature |
|---|---|---|
| B1/§3.2 kiro-cli removal, KAS-only engine | `dependencies.yaml` (kiro-cli component, image notes), `transport/kiro_signin.py`, `transport/login.py`, `transport/container_scripts/inject_auth.py`, `transport/container_scripts/read_auth.py`, `crews/_base/graduation/seed_kiro_db.py`, `crews/_base/graduation/Containerfile`, `crews/_base/admission/Containerfile:63` note, `crews/spec-ops/Containerfile:51` comment, `docs/configuration.md`, `docs/architecture.md`, tests (`tests/unit/test_kiro_signin.py`, `test_login.py`, `test_credentials_routes.py`) | kiro-cli auth injection + DB seed stale; sign-in guard needs a KAS-aware signal; api-key path likely still works (verify `kas_api_key_first` precedence) |
| §3.1 prerequisite endpoint semantics | `transport/kiro_signin.py` (lines 89-92 gate), `transport/lifecycle.py`/`transport/server.py` (login-command strings), `transport/captain.py:59` orientation text mentions kiro flows | dispatch guard would misjudge 0.17.0 crews |
| B2/B3/§3.3 sub-agent bounding | `transport/lifecycle.py:261,1315` (+ comment 1291), `transport/server.py:434`, `transport/config.py` (GA_ envs), `bin/lib/yaml_config.py`, `docs/configuration.md` | drop dead `subagent_max_turns` write; decide `agent.subagent_max_credits` policy; consider `subagent_stall_idle_secs` |
| §4.2 image pin | `crews/_base/admission/Containerfile:67`, `transport/config.py:362,587`, `config/ghostship.yaml.example:294`, `bin/lib/install_main.py:415,755-756`, `dependencies.yaml` (digest, labels, notes, review outcome) | new digest `sha256:178cf666…`; label-verification text obsolete; +~370 MB pull |
| §4.1 seal patch | `crews/spec-ops/patch_sandbox_seal.py`, `crews/spec-ops/Containerfile:69-70`, `tests/unit/test_sandbox_seal_patch.py` | **no change needed** (anchors verified); re-smoke only |
| B4/§3.6 codex mode handling | `crews/spec-ops/toolchains/codex.sh` (codex-acp@2.13.0 pin), `transport/tools.py:1158` (`INITIAL_AGENT_MODE` — dead in 0.16.1 and 0.17.0), `transport/lifecycle.py:1351-1359`, `docs/configuration.md` | re-verify codex headless flow; future lever `agent.codex_external_sandbox` when codex-acp#732 lands |
| B7/§3.7 claude project-settings gate | `crews/spec-ops/toolchains/claude.sh`, `crews/spec-ops/toolchains/claude-managed-settings.json` (user-level, unaffected), docs | workspace-repo `.claude` settings now need owner consent; headless crews hold them |
| B6/§3.4 approval/deny changes | `transport/lifecycle.py:1413` (still valid), docs | deny rules ship off (less friction); `hooks.auto_approve_subagent_spawn` unchanged; optional `hooks.fail_closed_unattended` |
| §3.9 new CLI/API surface | none required | additive only |

## 6. Open questions for the implementer (not decided here)

1. `agent.subagent_max_credits`: disable (0) or raise for SDD runs? (Policy — Ghostship currently relies on timeout-only bounding.)
2. kiro backend sign-in on 0.17.0: api-key-only crews (verify + `agent.kas_api_key_first: true`?), or rework IdC/SSO injection against the KAS auth seam?
3. Which readiness signal replaces `authenticated` in `kiro_signin.py` (`ready` vs `kas_bundle_route` vs spawn probe)?
4. Keep or retire `seed_kiro_db.py`/`inject_auth.py` once kiro-cli is gone from the base image.
5. Codex headless re-verification plan on 0.17.0 (read-only mode + Crew gate + `dangerously_skip_permissions`).
6. Image pin bump timing: v0.17.0 is stable and digest-verified; v0.18.0-rc.1 exists but is a prerelease — per `dependencies.yaml` policy, tags are candidates only and each upgrade needs digest correlation + smoke (TRN-431 pending items also still open: runtime seed/schema confirmation, podman build verification).

## 7. Source index

- Release/notes: `https://api.github.com/repos/kirodotdev/KiroCrew/releases/latest` (v0.17.0 body, assets incl. `stable-publication.json`)
- Tags: `.../tags` (v0.17.0 = `2cb0d6c6f8d4`, v0.16.1 = `bc4211ad58d1`, v0.18.0-rc.1)
- Compare: `.../compare/v0.16.1...v0.17.0` and reverse (lineage analysis §1)
- PR #48347: `https://github.com/kirodotdev/KiroCrew/pull/48347` (merged 2026-12-07)
- PRs #54500, #53448, #55019 (0.16.1 hotfix originals; ancestry verified vs v0.17.0)
- Source @ tags (raw + sdists): `src/kiro_crew/sandbox_launcher_parts/{mask_stages,pinned_mounts}.py`, `src/kiro_crew/sandbox_launcher{,_program}.py`, `src/kiro_crew/config/{resolution.py,schema_check.py,sections_agent.py}`, `config-baseline.json`, `src/kiro_crew/{kiro_prerequisite.py,kiro_prerequisite_service.py}`, `src/kiro_crew/dashboard/handlers/kiro_prerequisite.py`, `src/kiro_crew/dashboard/{messaging_api/spawn.py,server_runtime/mcp_routes.py,token_auth.py}`, `src/kiro_crew/agent_sdk/{backends_routing.py,kas_bundle.py,project_config_gate.py,claude_project_settings_gate.py}`, `src/kiro_crew/acp/kas_pin.py`, `src/kiro_crew/auth/bridge.py`, `src/kiro_crew/subagent_manager/admission/start_rungs.py`, `src/kiro_crew/constants.py`, `src/kiro_crew/unattended_fail_closed.py`, `docker/{Dockerfile,entrypoint.sh,compose.yaml}` @ v0.16.1/v0.17.0
- GHCR: anonymous token + manifest/config fetches for digests `sha256:178cf666…` (0.17.0) and `sha256:a7c5bc84…` (0.16.1)
- Local Ghostship repo reads: `crews/spec-ops/patch_sandbox_seal.py`, `crews/spec-ops/Containerfile`, `crews/_base/admission/Containerfile`, `crews/_base/graduation/{seed_kiro_db.py,Containerfile}`, `transport/{lifecycle,kiro_signin,tools,config,login,captain,crew_gateway,captain_engine,podman}.py`, `dependencies.yaml`, `config/ghostship.yaml.example`, `bin/lib/{install_main,yaml_config}.py`, `tests/unit/test_sandbox_seal_patch.py`, `CHANGELOG.md`, `docs/configuration.md`

— Wraith, TRN-440 step 1. Research only; no repo files modified, nothing committed.
