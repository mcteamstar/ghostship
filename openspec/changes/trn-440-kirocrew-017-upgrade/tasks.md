# Tasks

## 0. Verify assumptions before implementation

Prerequisites:
- An operator with a Kiro Builder ID or IAM Identity Center account signs in
  during 0.1 and 0.4. Those tasks cannot run without a human sign-in.
- Crews built from the pinned 0.17.1 image are required. The carrier crews listed
  on 2026-12-27 ran `0.16.0-spec-ops`. Use one of these: a carrier spec-ops build at the new pin
  (after 1.2 lands and the image builds), or a local rootless host with
  SELinux enforcing (task 8.2). Section 1 must land first either way.
- Task 0.1 records the access-token lifetime when it starts, and waits no longer
  than that lifetime plus 10 minutes. If the token does not expire in that window, record the result as
  inconclusive and stop.

Record each result in design.md under "Assumptions to verify". Section 1 (pin
bump) may proceed in parallel. Task 8.2 (build only) is exempt and runs as soon as 1.2 lands. Section 2
(retire the turn limit) does not depend on the sign-in and was done early on 2026-12-30. Every other task in
sections 3-8 waits for 0.1-0.5.

- [x] 0.1 (A1, observed 2026-12-30 in two rounds, see design A1; rotation itself not directly observed) Shared-vault refresh: start two crews from the pinned image,
  inject the same KAS vault bundle into both, sign in once, let the access
  token expire, and run one turn on each. Record whether the refresh token
  rotates and whether the other copy still works. Verification: observed
  behavior written into design.md. If the copies invalidate each other,
  write the single-refresher model into design.md D7 before any section 5 code.
- [x] 0.2 (A2) First-run seed: on a fresh 0.17.1 crew, confirm the gateway
  creates its own data home with no kiro-cli DB, and that the KAS vault
  appears only after sign-in. Re-confirm the access-token lifetime that 0.1
  recorded. Verification: directory listing before and after sign-in
  recorded, with the token lifetime.
  Result (2026-12-31, corsair): listings and lifetime recorded in design.md A2. Before sign-in the vault is absent. A crew launched on the same profile after sign-in holds `kas/.vault/secrets.enc`. Access-token lifetime is about 3600 s.
- [x] 0.3 (A3) Readiness predicate: read the 0.17.1 source for
  `GET /api/kas-login` (`usable`) and for the engine's spawn-time owner
  decision, and confirm they are the same predicate. Verification: both
  code locations cited in design.md.
- [ ] 0.4 (A4) Identity fingerprint: replace the vault bundle under a running
  kiro crew and confirm the next turn uses the new identity with no restart.
  Verification: observed turn result recorded.
- [x] 0.5 (A5) Login container: start a `ga-login` container from the pinned
  image with its default command, and confirm `POST /api/kas-login/device`
  answers under a minted owner cookie. Verification: response shape recorded.

## 1. Base-image pin bump to KiroCrew 0.17.1

- [x] 1.1 Re-verify the candidate digest live before touching anything: fetch the GHCR manifest for `ghcr.io/kirodotdev/kirocrew@sha256:4036e27429a43685f096e509e44a0adf1bed8a2c7ddb34cd73e582c62ed2bce8` (anonymous token), confirm multi-arch index, and confirm amd64/arm64 config labels `org.opencontainers.image.version=0.17.1`, `revision=c25b9ce0…`; record the per-arch digests. Verification: fetched manifest and labels match the values in `research-notes.md` §0 (the copy in this change directory).
- [x] 1.2 Update `KC_BASE_IMAGE` default in `crews/_base/admission/Containerfile:67` to the new digest and rewrite the stale comment block (drop the kiro-cli 2.37.1 / DB-seed notes at :26-66; record gateway version 0.17.1, digest, per-arch digests, KAS pin `0.66.179-node22.23.4` + manifest sha256 `be7c4397…af702`, verification date). Verification: grep shows the new digest as the ARG default; comment records version+digest+date per the crew-images spec.
- [x] 1.3 Update `kc_base_image` default in `transport/config.py:362` (and its dated comment at :358-361) to the same digest; leave the `KC_BASE_IMAGE` env override at :587 unchanged. Verification: unit test or REPL shows `TransportConfig.kc_base_image` equals the new digest and `KC_BASE_IMAGE` env still overrides.
- [x] 1.4 Update the comment in `config/ghostship.yaml.example:292-294` to name the 0.17.1 digest that `install.sh` auto-pins. Keep the `kc_base_image:` value empty: the empty value means auto-pin, and it must stay that way. Verification: the example's `kc_base_image:` line is still empty, and the comment names the 0.17.1 digest.
- [x] 1.5 Update `dependencies.yaml` kirocrew component (line 18 notes and the stale "pending" text at :27): version to 0.17.1 with the new index + per-arch digests, replace the dead "Both architecture images label the bundled Kiro CLI as 2.37.1" verification text with the version/revision-label + KAS-pin verification narrative, note the ~+370 MB KAS-bundle pull cost, and reconcile the TRN-431 status with task 1.9. Verification: the repo dependency check (manual, read-only per `installation/dependencies` spec) reports the kirocrew entry current with the new evidence and no stale-label wording.
- [x] 1.6 Confirm `bin/lib/install_main.py:415,755-756` build-arg passthrough needs no value change (it forwards `KC_BASE_IMAGE`); verify by tracing the default it resolves when the env var is unset. Verification: a dry-run or unit check shows the install build resolves the new pinned digest.
- [x] 1.7 Update the pin assertion in `tests/unit/test_config.py:185` to the 0.17.1 digest. Verification: `pytest tests/unit/test_config.py` passes.
- [x] 1.8 Update the digest text in `docs/architecture.md:15` (crew image description, KiroCrew 0.17.1) and the `KC_BASE_IMAGE` row in `docs/configuration.md:60`. Verification: grep shows no `a7c5bc84…` digest in `docs/` or `tests/`.
- [x] 1.9 Bring `dependencies.yaml` into line with the TRN-431 record. Lines 18 and 27 say seed/schema is pending. The archived TRN-431 task 3.1 is checked, and `crews/_base/admission/Containerfile:60-62` records the seed/schema check as verified on 2026-12-24. Update `dependencies.yaml` to say seed/schema is verified and that the outstanding items are the amd64 build and the podman build (task 8.2). Do not edit the archive. Verification: `dependencies.yaml` and the Containerfile comment list the same outstanding items.

## 2. Retire the dead subagent_max_turns write

The key is written in exactly one place: `transport/lifecycle.py`. The
`GA_SUBAGENT_MAX_TURNS` variable is read only there. `transport/config.py` and
`bin/lib/yaml_config.py` do not reference either name, and
`tests/unit/test_yaml_config.py:357-364` asserts the variable is absent from the
yaml config defaults. Nothing new is added for the variable.

- [x] 2.1 Remove `"subagent_max_turns": GA_SUBAGENT_MAX_TURNS` from `agent_overrides` in `transport/lifecycle.py`, the `_SUBAGENT_MAX_TURNS = 200` constant at :260, the `GA_SUBAGENT_MAX_TURNS` alias at :261, and the comment at :1291. Verification: a test launch generates no `subagent_max_turns` key, and `grep -rn GA_SUBAGENT_MAX_TURNS transport bin` returns nothing.
- [x] 2.2 Remove the mirrored constant at `transport/server.py:433` and its alias at :434. Verification: grep shows no `subagent_max_turns` or `GA_SUBAGENT_MAX_TURNS` in `transport/server.py`.
- [x] 2.3 Verify the variable is inert. Starting the transport with `GA_SUBAGENT_MAX_TURNS=300` set produces no `subagent_max_turns` key and no startup error. Do not add a warning or new config code. Verification: the launch test shows both results.
- [x] 2.4 Add an absence assertion for `subagent_max_turns` to the lifecycle config-generation tests in `tests/unit/test_lifecycle.py`, so task 2.1 has a regression test. (`tests/unit/test_yaml_config.py:357` already asserts absence and needs no change.) Verification: `pytest tests/unit/test_lifecycle.py -k agent_overrides` passes and fails if the write is restored.
- [x] 2.5 Add to `docs/configuration.md` the 0.17.1 bounding model: `agent.subagent_max_turns` is retired in KiroCrew 0.17.1, and the effective bounds are the spawn `max_turns`, `agent.subagent_max_credits` (default 5000, 0 = off; stated as fact, with no Ghostship override or policy task per the TRN-440 steering), and `subagent_timeout_secs`. The file never documented `GA_SUBAGENT_MAX_TURNS` or a 1000 ceiling, so nothing is removed. Verification: docs match the scenarios in `specs/crew-lifecycle/configuration/spec.md`.

## 3. KAS-aware dispatch readiness guard

- [x] 3.1 Rework `transport/kiro_signin.py:evaluate()` per design D3: stop consulting `GET /api/kiro-prerequisite`'s `authenticated` field; for sign-in methods (`builder-id`, `identity-center`) poll the crew gateway's `GET /api/kas-login` (owner cookie via the existing mint path) — `usable: true` → ok; `authenticated: false` → confirmed sign-out; unreachable/401/5xx → inconclusive (`ok: None`). For `api-key` method, ok when the credential is stored, with no gateway call. Keep `RECHECK_SECS`, the registry `kiro_signin` recording, and the `_AUTH_FAILURE_MARKERS` fail-closed path in `explain_failure` unchanged; update the module docstring and the "kiro-cli in the crew is not signed in" wording. Verification: `pytest tests/unit/test_kiro_signin.py` passes with cases: (a) `usable: true` → ok; (b) vault empty → blocked with login guidance; (c) gateway unreachable → inconclusive, dispatch allowed; (d) api-key method → ok without a gateway call; (e) expired-but-refreshable (`usable: true`) → ok; (f) dispatch error matching an auth marker → blocked.
- [x] 3.2 (done via the gateway status `profile` field, not the vault payload; no kiro-cli SQLite check remains) Replace the Identity-Center profile check in `evaluate()` (`_auth_payload_has_profile` over SQLite rows) with the equivalent check on the KAS vault credential bundle: the payload parses and, for `identity-center`, carries a profile identity. Verification: unit test covers a vault-bundle payload with and without profile identity; no test references the kiro-cli SQLite payload format.

## 4. Kiro login flow: KAS device-code sign-in (replaces the kiro-cli device flow)

- [x] 4.1 Rewrite `KiroLoginFlow` in `transport/login.py` per design D6: `initiate` starts the pinned-image `ga-login-<token>` container (gateway runs by default), waits for gateway readiness, mints the owner cookie (reuse `_mint_cookie`), and calls `POST /api/kas-login/device` with `{"provider": "builder_id"}` or `{"provider": "idc", "start_url", "region"}` (values from the request or `KIRO_IDENTITY_PROVIDER`/`KIRO_REGION`; a missing start URL → 400 before any container starts; a missing region also → 400 before any container starts (the `if not start_url or not region` check at `transport/login.py` lines 1827 to 1830 is kept; KAS login rulings decision 2)). Map `verification_uri_complete`/`user_code` onto the existing `login_url`/`code` response fields and keep `login_id` in `_login_pending`. Bound every call with a timeout; on failure nuke the container and clear pending. Remove the PTY/kiro-cli command construction, prompt patterns, and URL/code scraping for kiro. Verification: unit tests with a stubbed gateway API cover builder-id start, idc start (request + configured values), missing-input 400, unreachable auth service cleanup; grep shows no `kiro-cli login` remains in `transport/login.py`.
- [x] 4.2 Implement the poll path (`GET /login/kiro` → `POST /api/kas-login/poll {login_id}`): `pending` → keep pending; `choose_profile` → re-poll with the first offered `profile_arn` (parity with today's accept-the-default behavior); `authorized` → extract the vault bundle from the container's data home `kas/` (extraction keeps credential bytes out of argv, per the secret-delivery delta), store it as the flow profile's credential with method tag and IdC provider metadata (start URL and requested region); `expired`/`error` → nuke container, clear pending, report. Verification: unit tests cover each poll state, the profile pick, extraction failure cleanup, and stored-credential shape (0600, tagged, metadata recorded).
- [x] 4.3 Wire logout/cancel and lifecycle mechanics onto the new flow: `POST /logout/kiro` cancels via `POST /api/kas-login/cancel` then removes the container; the 900 s abandoned-flow sweep, the 409 concurrency guard, the atomic pending lock, and the own-container-name clear guard are unchanged. Verification: existing flow-lifecycle unit tests pass against the rewritten flow; logout-during-startup and logout-while-waiting-for-URL scenarios still hold.
- [x] 4.4 Keep the external route contract: `POST /login/kiro/{builder-id,identity-center,api-key}`, `GET /login/kiro`, `GET /login/kiro/profiles`, `POST /logout/kiro`, and the launch `not_authenticated` + `login_url`/`code` path keep their names, shapes, and status codes; update user-facing messages in `transport/lifecycle.py`/`transport/server.py` from kiro-cli/device-flow-of-the-CLI wording to KiroCrew (KAS) sign-in wording. Verification: endpoint tests pass unchanged in shape; grep of user-facing strings shows no unqualified "kiro-cli" sign-in claims.
- [x] 4.5 Update `tests/unit/test_credentials_routes.py` for the vault contract. It asserts the legacy kiro paths at :413 (`ga-kiro-auth` store path), :1185 ("stores a credential only once kiro-cli has ..."), and :1217 ("container kept for kiro-cli"). Verification: the file passes against sections 4-5 with no test naming `ga-kiro-auth` or kiro-cli.

- Section 4 note (2026-12-30): the KAS flow replaces the PTY flow for Kiro in `transport/login.py` (`KiroLoginFlow.initiate`, `kas_poll`, `kas_bundle`, `abort`, and `_handle_kas_login_get`). The vault is stored; propagation to running crews was not replaced, and it belongs to section 5. Task 4.5 is complete (verified 2026-12-31): `tests/unit/test_credentials_routes.py` has no kiro-cli assertions, and its 58 tests pass. Its `ga-kiro-auth` fixture paths test that the legacy file is left alone.

## 5. KAS credential storage and injection

- [x] 5.1 Store the kiro sign-in credential as the KAS vault credential bundle (base64 payload) in the existing credential store under the flow's profile; remove the `ga-kiro-auth` file read/write paths (`transport/lifecycle.py`) and treat any pre-upgrade `ga-kiro-auth` data as dead (ignored, never deleted; operators re-sign in once, documented in the completion report and `docs/configuration.md`). Verification: unit tests cover store/replace of a vault-bundle payload per profile at 0600; no code path reads `ga-kiro-auth` after the change.
- [x] 5.2 Replace `transport/container_scripts/inject_auth.py` and `read_auth.py` with the KAS vault injection/extraction scripts: stdin-delivered base64 bundle, no credential bytes in argv, install into the crew's KiroCrew data home `kas/`, non-secret summary line on success. Wire launch-time injection and login-completion propagation (backend + `acp_profile` filter unchanged, no crew restart — the gateway retires stale agents on the next turn via its identity fingerprint, assumption A4). Verification: unit tests for the scripts and the wiring; a test launch shows the vault present in the crew data home and the gateway accepting the sign-in.
- [x] 5.3 Keep the api-key path and add the precedence guard: `KIRO_API_KEY` injection at container creation is unchanged (`transport/tools.py`), and kiro crews whose resolved credential method is `api-key` get `agent.kas_api_key_first: true` in their generated config so the injected key wins over any stale stored sign-in in the crew home. Verification: config-generation test shows the key set for api-key-method kiro crews and absent for sign-in-method crews; smoke confirms an api-key crew authenticates even with a populated crew-home vault.
- [x] 5.4 WAIVED for 0.17.0 (KAS login rulings, decision 1): refresh rotation was not directly observed, both refresh rounds in design A1 passed, and the single-refresher model is not adopted. Direct observation is a follow-up. Gate: no 5.2 code merges until task 0.1 is recorded. If 0.1 shows that refresh rotation invalidates other copies, the single-refresher model is written into design.md D7 first, and 5.2 implements that model. Verification: design.md D7 names the chosen model with the 0.1 evidence.

- Section 5 note (2026-12-30): the vault installer (`transport/container_scripts/inject_kas_vault.py`) and `_inject_auth` now install the KAS vault, and the kiro-cli injection scripts, SQLite reader, and legacy `ga-kiro-auth` helpers are removed. The 0.1 refresh gate in 5.4 was not met before this code landed. Section 5 was built ahead of 0.1 on the user's instruction ("keep going", remove kiro-cli). The refresh-token question is still open, and a single-refresher model may still be needed.

## 6. Retire the kiro-cli DB seed

- [x] 6.1 Delete `crews/_base/graduation/seed_kiro_db.py`, its COPY/RUN step in `crews/_base/graduation/Containerfile` (:34, :36), the matching "MUST" note and stale kiro-cli comment block in `crews/_base/admission/Containerfile` (:26-66), `tests/unit/test_seed_kiro_db.py`, and the `RELEASING.md:90` release-checklist row (rewrite it as the KAS login smoke step, with the rollback note from design.md). Verification: image builds clean; grep across `crews/`, `tests/`, `docs/`, and `RELEASING.md` shows no seed references (except `docs/dependencies.md`, handled in 7.1); the `installation/crew-images` REMOVED delta and the `crew-lifecycle/memory-retrieval` REMOVED delta apply.
- [x] 6.2 Keep `bin/uninstall.sh` `ga-kiro-auth` handling unchanged: the legacy file stays, and `--purge-auth` still removes it. Update only the help and summary text to call the file legacy and ignored on KiroCrew 0.17.1. Verification: `pytest tests/unit/test_uninstall.py` passes with no behavior change.

## 7. Documentation sweep

- [x] 7.1 Update `docs/architecture.md` for the KAS-only engine (no kiro-cli in the base image), the KAS-pin provenance, the KAS sign-in/login-container flow, vault-bundle credential storage/injection, and the dispatch readiness signal. Update `docs/configuration.md` for the login/credential changes and the one-time re-sign-in migration after the upgrade. Update `docs/troubleshooting.md:355-361` (SQLite-injection design) and `:440` (kiro-cli sign-in troubleshooting), and `docs/dependencies.md:54` (the reviewer instruction to re-check `seed_kiro_db.py`). Verification: docs describe 0.17.1 behavior; no "bundled kiro-cli", kiro-cli DB, or `seed_kiro_db` claims remain in `docs/`.
- [x] 7.2 Correct remaining kiro-cli and Codex claims in comments, docs, and user-facing text. Targets: `transport/captain.py:59` (the `INITIAL_AGENT_MODE=agent-full-access` orientation wording, which the research records as inert on 0.16.1 and 0.17.1); `docs/configuration.md:82` and `docs/architecture.md:175` (the same variable described as the Codex mechanism); `transport/config.py:343` and `:503-509` (kiro-cli comments and the "kiro-cli identity" header); `transport/tools.py:866`, `:1110`, `:1270`, `:2190` (kiro-cli comments; the api-key injection at :1141 stays); `transport/podman.py:437` (PTY exec comment, whose only kiro caller section 4 removes); `transport/academy.py:703`; `tests/e2e/test_transport_e2e.py:15`; `tests/manual/MANUAL_TEST_DEDICATED_MACHINE.md`. Verification: `grep -rn "kiro-cli" transport tests` returns no line that claims crew sign-in, and the operator-host non-goal files are the only other matches (none are in these directories).

## 8. Build + smoke verification

- [x] 8.1 Run `tests/unit/test_sandbox_seal_patch.py` and re-run `crews/spec-ops/patch_sandbox_seal.py` against the v0.17.1 `mask_stages.py` to confirm both anchors still match exactly once (research already verified; this is the regression gate). Verification: patch applies, output compiles, unit test green.
- [x] 8.2 Rootless-Podman build of the spec-ops image on a SELinux-enforcing host with the new pin (TRN-431 pending item, per task 1.9). Verification: image builds; seal patch step passes; no anchor-drift build failure. This build also unblocks section 0 (see its prerequisites).
- [ ] 8.3 (partly done 2026-12-30: an Identity Center sign-in through the local Podman machine's transport on 0.17.1, a launched Kiro crew, and a shell turn that ran `echo SHELL_OK` through the gateway; the Builder ID, api-key, claude, codex, guard, and multi-crew refresh checks are still open) Per-backend smoke on the built image, one fresh crew per backend: (a) kiro sign-in crew — complete a KAS device sign-in through the transport login routes (builder-id and, where IdC is configured, identity-center), dispatch a task, confirm the KAS engine runs it; (b) kiro api-key crew — dispatch with `KIRO_API_KEY` + `agent.kas_api_key_first`, including against a crew home holding a stale vault; (c) claude crew — user-level settings; confirm whether any workspace-repo `.claude` settings are depended on; (d) codex crew — under the new `mode=read-only` handling (crew-images Codex scenarios). Also observe the readiness guard end to end (signed-in crew dispatches; signed-out crew is blocked with login guidance; unreachable gateway stays inconclusive) and one multi-crew kiro run past the token-refresh margin. Verification: each dispatch completes a turn; guard outcomes recorded in the change notes and `dependencies.yaml`.
- [x] 8.4 (done 2026-12-30: review recorded in `dependencies.yaml`; TRN-431 seed/schema superseded by 6.1 and podman build satisfied by 8.2; amd64 build of the 0.17.1 pin still open) Record the final review outcome (dated, per the maintainer review cadence spec) in the `dependencies.yaml` review block, and close the TRN-431 pending items there (runtime seed/schema is superseded by task 6.1; the podman build is satisfied by 8.2). Do not edit the archived TRN-431 change. Verification: the `dependencies.yaml` review block records the completion and the TRN-431 archive is unchanged.

## 9. Quality-review fixes (Banshee review trn440-quality-9ad5893b, 2026-12-30)

- [x] 9.1 Repair `tests/integration/test_kiro_profile_login.py`, which the KAS rewrite left stale: it monkeypatched the removed `lifecycle._write_auth_file`/`_read_auth_from_crew` and its pending fixture lacked `kas: True`, so the profile-aware device-login test failed at collection. The test now drives the KAS completion path (`kas_poll` pending → authorized, `kas_bundle` extraction) and asserts the vault bundle is stored under the named profile. Verification: `pytest tests/integration/test_kiro_profile_login.py` passes.
- [x] 9.2 Guard `GET /login` against a KAS flow that has not begun yet: a poll arriving while `initiate` is still starting the login container (no `login_id`/`base_url`/`cookie` in the pending dict) hit a `KeyError` in `kas_poll` and answered 500. `_handle_kas_login_get` now reports `{"status": "pending"}` until the device sign-in has a `login_id`. Verification: new unit test in `tests/unit/test_kas_login_flow.py` (`test_starting_flow_without_a_login_id_reports_pending`); suite green.
- [x] 9.3 Correct stale pointers left by the rewrite: the launch-path comment in `transport/launcher.py` still said device flows "inject the SQLite auth rows" (now the KAS vault bundle), and `docs/troubleshooting.md` named `_read_auth_from_crew` as a current location (removed in 0.17.x).

## Workflow follow-up

- Report the plan back through TRN-440 step 3; do not start implementation from this change without a new dispatch.
- Archive the change after the project's review requirements are satisfied.
