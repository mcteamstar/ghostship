# Design

## Context

See proposal.md — Why. Current state that shapes the approach:

- Ghostship pins KiroCrew 0.16.1 by immutable GHCR digest in three source
  files (`dependencies.yaml:18`, `crews/_base/admission/Containerfile:67`,
  `transport/config.py:362`), with copies in docs and tests. The
  `config/ghostship.yaml.example:294` value is empty on purpose: `install.sh`
  auto-pins it. `bin/lib/install_main.py:415,755-756` only forwards
  `KC_BASE_IMAGE`. The `installation/crew-images` spec
  requires build definition and config default to move together, with the
  digest recorded in the `KC_BASE_IMAGE` comment.
- Research (TRN-440 step 1,
  `openspec/changes/trn-440-kirocrew-017-upgrade/research-notes.md`)
  verified the v0.17.0 index digest
  `sha256:4036e27429a43685f096e509e44a0adf1bed8a2c7ddb34cd73e582c62ed2bce8`
  live on GHCR (multi-arch, labels `version=0.17.0`,
  `revision=c25b9ce0…`), and that the 0.16.1 hotfixes are all ancestors of
  v0.17.1 (the "diverged" compare status is a cherry-pick artifact).
- KiroCrew 0.17.1 removes kiro-cli from the image: every Kiro chat runs on
  Crew's own KAS engine (bundled by default, pinned by `acp/kas_pin.py`),
  sign-in moves to Crew's vault under `<data_home>/kas` (AES-256-GCM, key
  co-located at `kas/.vault/.vault_key`), and the entrypoint persists an
  injected `KIRO_API_KEY` into the data-home `.env`
  (`agent.kas_api_key_sign_in` defaults on; a stored sign-in wins unless
  `agent.kas_api_key_first`).
- The 0.17.1 gateway exposes an owner-gated KAS login HTTP API
  (the route list below comes from the research crew's design notes, not from
  `research-notes.md`, so it stays unverified until tasks 0.3 and 0.5 run): `GET /api/kas-login` (status:
  `authenticated`, `usable`, `expired`, `has_refresh_token`,
  `refresh_rejected`, `profile`), `POST /api/kas-login/device` (returns
  `login_id`, `user_code`, `verification_uri_complete`), `/poll`
  (pending | authorized | expired | error | `choose_profile`), `/profiles`,
  `/cancel`, `/logout`, and the api-key save/remove routes. This is the
  structured replacement for PTY-scraping `kiro-cli login`.
- Ghostship already talks owner-authenticated to crew gateways: it mints a
  token with `kirocrew token --ttl 24h` inside the container and exchanges
  it for a dashboard session cookie (`transport/lifecycle.py:_mint_cookie`).
  The same path authenticates against the login container's gateway — the
  login container's default entrypoint command already runs the gateway
  today; the kiro-cli PTY ran beside it.
- `transport/kiro_signin.py` gates dispatch on `prereq.get("authenticated")`
  from `GET /api/kiro-prerequisite`. On 0.17.1 that field is kiro-cli's own
  answer and can never observe KAS sign-in (kiro-cli removed; handler
  comment: "A workload host's chat runs on KAS with its JWT-SVID, which
  kiro-cli's probe cannot see"), so the guard would refuse every kiro
  dispatch.
- `transport/lifecycle.py:260-261,1315` hardcodes `_SUBAGENT_MAX_TURNS = 200`
  and patches `subagent_max_turns` into crew configs. `transport/server.py:433-434`
  holds a mirrored constant, with no write. The key is retired in 0.17.1
  (warned at load, dropped on save).
- The kiro credential path today: `KiroLoginFlow` PTY-scrapes
  `kiro-cli login --use-device-flow` in a `ga-login-<token>` container,
  polls the container's SQLite auth DB (`read_auth.py`), stores
  `ga-kiro-auth`, and injects rows into crews via `inject_auth.py` against
  an image-baked seed (`crews/_base/graduation/seed_kiro_db.py`). Every
  link dies with kiro-cli.
- Upstream 0.17.1 translates a stored or requested backend `"kiro"` to the
  KAS runtime at the boundary (`agent_sdk/backends.py`: `STORED_BACKEND_KIRO
  = "kiro"` → `ACP_BACKEND_KAS`; "the removed Kiro CLI harness's id … is
  therefore the WIRE name, translated here"). Ghostship's registry values,
  `crews()` output, and `"backend": "kiro"` spawn bodies stay valid.
- The sandbox seal patch (`crews/spec-ops/patch_sandbox_seal.py`) was run
  against v0.17.0's `mask_stages.py` during research: both anchors match
  exactly once, patched output compiles, renderer mechanics unchanged. No
  code change needed; only a re-smoke.
- Spawn contract is intact: the `/api/spawn` fields Ghostship sends
  (`transport/captain_engine.py:318`, `transport/crew_gateway.py:297-336`)
  are untouched by the 257-line upstream spawn diff; the 1000 clamp removal
  does not affect Ghostship bodies.
- TRN-431 status conflicts between records. `crews/_base/admission/Containerfile:60-62` says the
  runtime seed/schema check and the arm64 build were verified on 2026-12-24, with amd64 pending.
  `dependencies.yaml` lines 18 and 27 say seed/schema is pending, which is stale. The archived TRN-431
  task 3.1 is checked. Task 1.9 updates `dependencies.yaml`. The outstanding items were the amd64 build
  and the podman build (task 8.2). Both are now done: the amd64 build is verified on carrier (2026-12-31), and the podman build is task 8.2. The seed/schema item is superseded by the seed retirement decision D8.

## Goals / Non-Goals

**Goals:**

- Move the pin to the verified 0.17.1 digest with build definition,
  config default, example config, install passthrough, and dependency
  inventory moving in one coherent change.
- Replace the label-based ("bundled Kiro CLI 2.37.1") verification narrative
  with version/revision label + KAS-pin verification.
- Adopt the Kiro agent backend on KAS end to end: KAS device-code sign-in
  (Builder ID / IdC) as the main path, API key as the secondary path,
  vault-bundle credential storage and injection, the seed retired, and the
  dispatch guard moved to a KAS-aware signal — replacing kiro-cli
  everywhere Ghostship depends on it.
- Keep every external contract operators and clients already use: login
  routes, `login_url`/`code` responses, pending/complete polling, profile
  semantics, `not_authenticated` launch behavior, backend names.
- Remove the dead `subagent_max_turns` write and correct the docs.
- Produce a smoke/verification checklist that closes the TRN-431 pending
  items for the new image, with one smoke run per backend on a built image.

**Non-Goals:**

- Operator-host kiro-cli references are out of scope: `README.md:47,67,72,114`, `bin/setup.py`,
  `bin/lib/wizard.py:87`, the `ghostship` CLI help text, `.claude-plugin/PACKAGING.md` and its skills,
  and `academy/mcp/README.md:19`. Task 7.2 does not touch them.

- No adoption of new 0.17.1 surfaces (new Crew API routes,
  `computer_use.*`, feature previews, `agent.role_models`, failover,
  `hooks.fail_closed_unattended`, `agent.kas_auto_background`).
- No codex-acp upgrade; `agent.codex_external_sandbox` stays absent until
  codex-acp#732 ships.
- No v0.18.0-rc.1 evaluation (prerelease; out of policy for this change).
- No `agent.subagent_max_credits` policy work — ruled a non-issue by the
  Admiral (TRN-440 steering); no tasks, no config writes, no decision flag.
- No changes to operator-host tooling that references the operator's own
  kiro-cli (`ghostship setup`/`init` harness detection on the laptop) —
  that is not the crew image and is out of scope.

## Decisions

### D1. Pin by immutable index digest, verified live before the change lands

Use `ghcr.io/kirodotdev/kirocrew@sha256:4036e274…2bce8` (KiroCrew 0.17.1)
exactly as `dependencies.yaml`'s version policy demands ("tags are candidates
only; correlate each release with the published image digest"). The GHCR index
and both architecture configs report version 0.17.1 and revision `c25b9ce0`.
Superseded history: the first pin, the 0.17.0 index `sha256:178cf666…b0f4`, was
replaced by the 0.17.1 digest before the release. Alternative considered:
floating `0.17.1` tag — rejected, violates the pin strategy and the "pin prefers
an immutable reference" scenario.

### D2. Verification narrative moves from Kiro CLI label to KAS-pin provenance

The old check ("both architecture images label the bundled Kiro CLI as
2.37.1") is dead — the label is gone. Replacement: `org.opencontainers.image.
version`/`revision` label checks per architecture, plus the KAS engine pin
recorded from the image (`src/kiro_crew/acp/kas_pin.py`:
`KAS_PIN_VERSION = "0.66.179-node22.23.4"`, manifest sha256
`be7c4397…af702`). Record all of it in the `KC_BASE_IMAGE` comment and
`dependencies.yaml` notes, per the crew-images spec. Alternative: drop
verification to labels only — rejected; the KAS bundle is now the execution
engine for every kiro chat, so its pin is the provenance that matters.

### D3. Readiness gate keys on the crew's KAS sign-in state (`GET /api/kas-login`), never on the prerequisite `authenticated` field

Decision (was research open question 3, now made): `transport/kiro_signin.py`
stops calling `GET /api/kiro-prerequisite` for its verdict. The new signal
is the crew gateway's own KAS sign-in state:

- **Decision (2026-12-30):** a stored sign-in that is `authenticated` but not `usable` blocks dispatch. The engine would fail the spawn anyway.
- **Sign-in methods (`builder-id`, `identity-center`):** poll
  `GET /api/kas-login` (owner cookie via the existing mint path).
  `usable: true` → signed in (this is the same predicate the engine's
  spawn-time owner decision reads, so guard and engine cannot disagree).
  `authenticated: false` → the vault holds no identity, which on the KAS
  bundle route IS a confirmed sign-out (the vault is the engine's only
  credential) → block with login guidance. Gateway unreachable, 401/403,
  or 5xx → inconclusive; allow the real dispatch to decide (existing
  `ok: None` semantics).
- **api-key method:** credential-present check transport-side; no gateway
  call (the key is injected at container creation and the entrypoint
  persists it; `agent.kas_api_key_sign_in` defaults on).
- `GET /api/kiro-prerequisite` is not read for the verdict, including its
  `sandbox_unavailable` field. The crew-images sandbox scenario maps to the
  inconclusive branch above, with the same handling as an unreachable gateway.
- The `_AUTH_FAILURE_MARKERS` fail-closed path in `explain_failure` is
  unchanged (research verified the marker strings are still current), and
  the `RECHECK_SECS` staleness recheck is unchanged.

Why not the alternatives the research listed: `ready` from the
prerequisite endpoint is a kiro-cli-probe latch that is meaningless without
kiro-cli (and is only forced True for workload pods, which Ghostship crews
are not); `kas_bundle_route` is a constant route fact (`acp_backend ==
"kas"`), not a sign-in state; a spawn probe costs a real dispatch and its
side effects. `GET /api/kas-login` is the endpoint the gateway's own sign-in
card polls — it reports exactly the state the engine consumes. Upstream 0.17.1
made the same call for its own dashboard: ordinary sends are ungated and
"the real ACP attempt is the authority"; Ghostship keeps a guard only where
it can be conclusive, and stays inconclusive otherwise.

### D4. Delete the `subagent_max_turns` write rather than keep writing an ignored key

0.17.1 warns once and drops the key on save; keeping the write would only
generate load-time warnings and confuse operators. Remove the key from
`agent_overrides` (`transport/lifecycle.py`), the mirrored constant
(`transport/server.py:433-434`), and the `GA_SUBAGENT_MAX_TURNS` alias. Nothing reads the alias after the
lifecycle write is removed, so the variable becomes inert. No warning and no config code are added,
because `transport/config.py` and `bin/lib/yaml_config.py` never referenced either name. Docs are
updated (task 2.5). Keep
`subagent_timeout_secs` untouched. The credit-budget cap needs no action:
the Admiral ruled the 5000-credit default a non-issue (TRN-440 steering),
so Ghostship neither writes nor overrides `agent.subagent_max_credits`;
docs state the bounding model (spawn `max_turns`, credit budget, deadline)
as fact.

### D5. Seal patch: no code change, re-smoke only

Anchors verified compatible against v0.17.0 (research §4.1). Keep
`patch_sandbox_seal.py` and its unit test as-is; add a re-verification step
to the smoke checklist because new upstream mount stages (bus sockets,
ssh-include stand-ins) add mounts the old smoke never saw. Ghostship crews
run `agent.sandbox: "off"`, so this only matters where a sandbox engages.

### D6. KAS device-code sign-in is the main login path; the API key is secondary

Decision (was flagged conflict C2 / research open question 2, per Admiral
steering): the kiro login routes keep their external contract and their
`ga-login-<token>` login container from the pinned image — whose gateway
already runs by default — but `KiroLoginFlow` is rewritten onto the
container gateway's KAS login HTTP API instead of a PTY running
`kiro-cli login`:

1. `initiate`: start the login container, wait for the gateway, mint the
   owner cookie (reuse `_mint_cookie`), then
   `POST /api/kas-login/device {"provider": "builder_id" | "idc",
   "start_url"?, "region"?}`. A start URL and a region are required for `idc`. Ghostship keeps that
   check. 0.17.1 can derive a region from the start URL host
   (`auth/service.py:_portal_region`), but Ghostship does not rely on it. The response's `verification_uri_complete`
   and `user_code` map onto the existing `login_url`/`code` fields;
   `login_id` is kept in `_login_pending`.
2. Poll (`GET /login/kiro`): `POST /api/kas-login/poll {login_id}`.
   `pending` → keep polling; `choose_profile` (IdC multi-profile) →
   re-poll with the first offered `profile_arn` (parity with today's
   accept-the-highlighted-default behavior); `authorized` → complete;
   `expired`/`error` → nuke the container, clear pending, report.
3. Complete: extract the vault bundle from the login container's data home
   (`kas/` directory: `secrets.enc` + co-located `.vault_key`, so the
   bundle is self-contained and decryptable in any crew container of the
   same image), store it as the flow profile's kiro credential payload
   (method tag `builder-id`/`identity-center` unchanged; IdC credentials
   also record the start URL and the requested region),
   propagate to running kiro crews, nuke the container.

All calls to the login container are bounded by timeouts; a failure at any
step nukes the container and clears `_login_pending` (the existing cleanup
contract). The 900 s abandoned-flow sweep, the 409 concurrency guard, the
atomic pending-lock, logout-cancels-pending, and the profile-scoped storage
contracts are unchanged — they are container/flow mechanics, not kiro-cli
mechanics. The PTY device-details requirement is removed: the URL and code
now arrive as structured JSON, and the gateway's coded errors (400/409/502)
replace the menu/101-header handling.

Why not api-key-only as the main path: the Admiral's ruling (TRN-440). Why
not reworking credential injection against a live crew gateway instead of a
login container: the login container preserves the ephemeral-login spec
contract ("login containers use the pinned image"), keeps login independent
of crew lifecycle, and reuses the existing container/TTL/cleanup machinery.

Profile selection, two distinct concepts kept apart: Ghostship credential
profiles (`kiro/default`, `kiro/corp`, …) are unchanged; the Kiro IdC
profile (which Kiro profile a company sign-in runs as) is chosen by the
gateway during sign-in — the flow takes the first offered profile ARN and
records the start URL and requested region, not the profile's region or account. Re-picking a stored
sign-in's Kiro profile later is available through the same gateway API but
is not part of this change's contract.

### D7. Credential storage and injection move to the KAS vault bundle

The kiro credential payload becomes the base64-encoded vault bundle
(the `kas/` directory contents). Storage keeps every existing rule: one
credential per backend+profile, `0600`, atomic writes, payload never logged
or returned. Injection: a new stdin-delivered script installs the bundle
into the crew's KiroCrew data home `kas/` at launch, and login completion
propagates it to running kiro crews (backend + `acp_profile` filter
unchanged) without a restart — the gateway treats the vault as part of its
identity fingerprint and retires stale agent processes on the next turn.
`inject_auth.py`/`read_auth.py` and the `ga-kiro-auth` file are removed;
extraction from the login container uses the same stdin/argv hygiene (no
credential bytes in `argv`, per the secret-delivery contract).

The api-key path stays secondary but correct: `KIRO_API_KEY` injection is
unchanged (the 0.17.1 entrypoint persists it into the data-home `.env`),
and api-key-method kiro crews get `agent.kas_api_key_first: true` in their
generated config so the injected key wins over any stale stored sign-in
already in the crew home. Sign-in-method crews get no `KIRO_API_KEY`.

**Waiver (2026-12-31, KAS login rulings decision 1).** The single-refresher model is not adopted for 0.17.0. Task 5.4 is waived on the evidence in design A1: both refresh rounds passed. Refresh rotation itself was not observed, and direct observation is a follow-up.

### D8. The kiro-cli DB seed is retired, not reworked (was flagged conflict C1 / research open question 4)

The 0.17.1 image carries no kiro-cli and no kiro-cli SQLite DB, so the seed
requirement ("seed matches the base-image migration schema") is
unsatisfiable and its subject is gone. Nothing replaces it: the gateway
seeds its own data home at first run (unchanged behavior, verified by
research §3.2), and the KAS vault is created lazily at first sign-in.
Removed: `crews/_base/graduation/seed_kiro_db.py`, its graduation
Containerfile COPY/RUN step, the admission Containerfile "MUST" note and
stale kiro-cli comment block, the `installation/crew-images` seed
requirement (REMOVED delta), the `crew-lifecycle/memory-retrieval` seed-schema requirement (REMOVED
delta), and the seed schema test. The TRN-431 pending
item "runtime seed/schema confirmation" is superseded by this decision.

### D9. Backend naming is unchanged; `"kiro"` remains the wire name

0.17.1 translates a stored or requested `"kiro"` to the KAS runtime at the
boundary (`agent_sdk/backends.py`). The crew registry keeps `acp_backend:
"kiro"`, `crews()` keeps reporting it, and every `/api/spawn` body keeps
`"backend": "kiro"` — the `crew-lifecycle/backend` spawn-naming requirement
needs no delta and no code change. The backend spec's deltas are confined
to the runtime note (kiro runs on KAS) and the launch-authentication
wording.

## Resolved spec conflicts (were "Flagged spec conflicts")

The three conflicts the previous revision of this plan flagged are now
decided; the deltas encode the decisions:

- **C1 — kiro-cli DB seed requirement vs kiro-cli removal → RESOLVED:
  retire the seed** (D8). `installation/crew-images` gets a REMOVED delta
  for "kiro-cli DB seed matches the base-image migration schema".
- **C2 — kiro device-flow login specs vs kiro-cli removal → RESOLVED: full
  KAS adoption** (D6, D7). Deltas land in `auth/crew-login`,
  `auth/backend-login`, `auth/backend-credentials`, `auth/crew-credentials`,
  `auth/secret-delivery`, and `crew-lifecycle/backend`. The api-key-only
  option is kept only as the secondary method, never the main path.
- **C3 — `agent.subagent_max_credits` policy → CLOSED as a non-issue** by
  Admiral ruling (TRN-440 steering). No spec delta, no task, no config
  write; docs describe the bounding model as fact (D4).

Specs reviewed and deliberately left unchanged, with reasons:

- `crew-lifecycle/configuration` and `crew-lifecycle/governance` Codex requirements that say
  Ghostship SHALL set `INITIAL_AGENT_MODE=agent-full-access`: the variable is inert, per the
  research (B4), but setting it is harmless. This change keeps the requirements and the setting.
  Task 8.3(d) confirms the 0.17.1 Codex mechanism. Only then is a MODIFIED delta written. Docs and
  comments (task 7.2) say the variable is inert on 0.17.1.

- `auth/credential-profiles`: the profile contract is payload-opaque — the
  vault bundle is just the kiro payload like any other; method names,
  routes, profile resolution, and migration rules are unchanged.
- `auth/launch-profile-selection`: profile resolution, registry recording,
  and post-login injection filtering are unchanged; the "kiro device flow"
  it names survives as the KAS device-code flow (D6).
- `academy/backend-delivery`: Ghostship's behavior (exec `.agents/setup`
  with no backend argument, detection left to the script) is unchanged; the
  external `.agents/setup` script's harness detection on a kiro-cli-free
  image is a smoke-check item, not a spec change.
- `cli`, `installation`, `installation/client-only`, `mcp/*`: their
  kiro-cli references are operator-host harness detection or the shared
  `mcpServers` JSON format — neither is the crew image.
- `configuration/file`, `configuration/yaml`: stale parenthetical wording
  only ("kiro-cli uses its own per-session identity"); behavior unchanged.

## Assumptions to verify

Results from tasks section 0, run 2026-12-29 on a fresh 0.17.0 crew image
(`localhost/spec-ops:trn441`, based on the pinned digest). Tasks 0.1 and 0.4 need
a human Kiro sign-in and are still open.

- **A1: refresh tokens and shared vaults.** Partly observed, not settled. Two scratch crews (`login`, `copy`) held copies of one signed-in vault. The engine refreshed both before the access token expired at 02:33 UTC, at about 02:30:27 UTC, and both stayed usable: `usable` true and `refresh_rejected` false afterwards, with one Kiro turn each completing with `SHELL_OK`. The vault files then differed between the crews, so each refresh wrote its own bundle. The two refreshes landed within milliseconds of each other, so the test did not show that a refresh with an already-rotated token succeeds. Staggered run (2026-12-30, 04:05 to 04:08 UTC, pinned 0.17.0 image, stored `kas-e2e` vault): crew `trn440-refresh-a` launched first. Its access token had expired, so it had to refresh before its turn, and the turn returned `DONE`. Crew `trn440-refresh-b` launched from the stored copy after A had refreshed. It refreshed from the older token, and its turn returned `DONE`. Crew `trn440-refresh-c` launched from the stored copy after both and also returned `DONE`. In this run the older token still worked after another crew had refreshed, so the copies did not invalidate each other. Not observed: whether the refresh token rotates (the vault contents stay inside the crews), and what happens at the next expiry, when each crew refreshes its own newer token. Second round (2026-12-30, crews `trn440-round2-a`, `-b`, and `-c`): each crew launched from the stored `kas-e2e` vault between 04:47 and 04:48 UTC and refreshed at launch. Each then kept an enabled interval job, which kept it running, so none restarted. A restart would have re-injected the stored vault and tested the stored token instead of the crew's own. At the check, each crew's uptime was about 70 minutes, which confirms no restart. Each scheduled turn ran about an hour after launch, past the access-token expiry, and returned `DONE` (outcome completed, 9 to 12 seconds). Those turns used each crew's own refreshed token. The three refreshes did not invalidate one another. Not observed: whether the refresh token rotates, since the vault contents stay inside the crews. D7 is unchanged, because no copies invalidated each other in either round.
- **A2: first-run seed and lazy vault.** Confirmed on KiroCrew 0.17.1 on corsair (2026-12-31). Before sign-in, the login container's data home has `kas/` with only `signout.lock`, no `kas/.vault/secrets.enc`, and a root `.vault/` with only `autonudge-row-digests.json`. No kiro-cli database exists. The database files present are the gateway's own: `memory.db`, `memory_index.db`, `sessions/.index/session_index.db`, `tasks/tasks.db`, `workspace/knowledge/knowledge.db`, and `skill_search_index.sqlite3`, plus browser-profile `.db` files in a crew. An earlier note said the skill index was the only SQLite file. That was wrong. After sign-in, a crew launched on the same profile holds `kas/.vault/secrets.enc` (4710 bytes) and `kas/.vault/.vault_key` (32 bytes). The login container was removed right after authorization, so the write itself was not captured. The credential record's `stored_at` is 2026-12-31 01:33:35.97 UTC. Access-token lifetime is about one hour. `expires_at` is 2026-12-31 02:33:33.14 UTC, which is 3597 s after the credential was stored. The token was issued a few seconds before storage, so the lifetime is about 3600 s. The exact issue time is not recorded.
- **A3: readiness predicate. Refuted in part.** `GET /api/kas-login` reports
  `usable` from `KasToken.is_usable()` (`auth/service.py:632`, `auth/store.py:110`:
  access token outside the refresh margin, or a refresh token present). The
  spawn-time owner decision does not use that predicate. It uses
  `vault_holds_identity()` (`auth/bridge.py:60`), which is true for any stored
  entry, lapsed or not. A lapsed entry without a refresh token therefore gives
  `usable: false` and still a Crew-owned spawn that fails with "not signed in".
  D3 is wrong on this point. Decision needed: whether the guard blocks on
  `usable: false` with `authenticated: true`. That is the conservative choice,
  and it matches what the engine would do.
- **A4: identity fingerprint.** Confirmed on KiroCrew 0.17.1 on corsair (2026-12-31). A running kiro crew (`trn-440-0-4-replace`, profile `a4-test`) held the vault from a first sign-in. A second sign-in to the same profile completed at 01:47:30 UTC, and the transport replaced the stored credential. The running crew's `kas/.vault/secrets.enc` changed SHA-256 content hash from `15ad009af392328d9802f1d736ff3cacf3fb78709232c61f9ae9c805a2740fd3` to `1d87d5601e1873d2681b1cd1ffe9589147335981be00f3bb25d37de2addb2ff7`. The container `8c5faba8909e` was not restarted. Its token `expires_at` moved from 02:45:22 UTC to 02:47:27 UTC. A turn started after the swap returned `SWAPPED` (outcome completed, 6 s). Not observed: whether the gateway retired the stale agent process, since that needs process-level inspection. The second sign-in used the same account as the first.
- **A5: login container gateway.** Confirmed. `POST /api/kas-login/device`
  with `{"provider": "builder_id"}` under a minted owner cookie returns
  `login_id`, `user_code`, `verification_uri_complete`, and `expires_at`.
  `POST /api/kas-login/cancel` returns `{"ok": true}`. The test used a
  spec-ops crew container, not a `ga-login` container; the gateway and routes
  are the same.

## KiroCrew 0.17.1 delta review

Compared the 0.17.0 and 0.17.1 image trees (2026-12-30). 15 modules changed, 1 added. Relevant to us:

- **Identity Center region (`auth/service.py`, `auth/login/control_plane.py`).** A portal start URL names its region, and GovCloud `us-gov-home` hosts default to us-gov-west-1. An empty region is valid upstream now. Ghostship keeps its own check that requires a region (`transport/login.py` lines 1827 to 1830), per KAS login rulings decision 2.
- **Company SSO loopback (`auth/login/external_idp.py`, `auth/login/endpoints.py`).** A typed GovCloud region must match the organisation's partition. Ghostship uses the device flow (`begin_device`), not this loopback path, so no code change follows.
- **Claude history (`agent_sdk/capabilities.py`).** Claude now keeps history when a turn fails without an answer. Ghostship claude crews need no change, but the Bot retry fix should be checked in task 8.3(c).
- **Unchanged.** The KAS login handler (`dashboard/handlers/kas_login.py`), the KAS pin, the spawn path, and the config schema. The route contract in design D6 still holds.

## Risks / Trade-offs

- [Shared vault across crews: refresh-token rotation could invalidate copies
  held by other crews] → not assumed safe (assumption A1). Section 5 does not
  start until task 0.1 records the result. If rotation invalidates other
  copies, the single-refresher model is chosen first. The earlier comparison
  to today's shared kiro-cli rows was never verified, so it is not relied on.
- [Existing deployments carry `ga-kiro-auth` kiro-cli rows that are dead on
  0.17.1] → documented one-time migration: after the upgrade, kiro crews
  report `not_authenticated` and the operator re-runs `ghostship auth login
  kiro` once; the stale file is ignored, not auto-migrated (there is
  nothing to migrate it into).
- [KAS login API shape drift between 0.17.1 and later upstream releases] →
  the pin is immutable; any future gateway upgrade re-runs this change's
  smoke checklist per the dependencies review cadence.
- [0.17.1 keeps each Kiro token inside its own AWS partition] → the credential bundle is copied
  whole, so the partition travels with it. Verify on a GovCloud profile in task 8.3 if one is available.
- [Podman build still unverified on this host class (TRN-431 carry-over)] →
  the smoke checklist requires a real rootless-Podman build + fresh-crew
  dispatch before the pin is called release-ready.
- [+370 MB per image pull (KAS bundle staged by default)] → accepted cost;
  noted in `dependencies.yaml`.
- [Codex headless flow unverified under new `mode=read-only` handling] →
  explicit smoke item; `INITIAL_AGENT_MODE` was already dead in 0.16.1, so
  no regression is expected, but the crew-images Codex scenarios must be
  re-run.
- [Headless claude crews hold workspace `.claude` settings behind the new
  owner-consent gate] → verify in smoke whether any Ghostship crew depends
  on repo-level `.claude/settings.json`; user-level settings are untouched.

## Migration Plan

1. Land pin bump + dead-key removal + docs (independent, revertible).
2. Land the KAS adoption: login-flow rewrite, credential storage/injection,
   seed retirement, readiness guard — each with its unit tests.
3. Build the spec-ops image on a rootless-Podman host; run the smoke
   checklist: seal-patch build, per-backend fresh-crew smoke (kiro
   sign-in, kiro api-key, claude, codex), KAS login end-to-end through the
   transport routes, guard behavior, KAS-pin verification, multi-crew kiro
   token-refresh observation. Scope narrowed on 2026-12-31 by owner decision to kiro sign-in and codex; see task 8.3.
4. Record review outcome in `dependencies.yaml` (dated, per the review
   cadence spec) and close TRN-431 pending items if the build verifies.
5. Rollback: revert the pin sites and the adoption commits. 0.16.1 crews run
   the old kiro-cli path, which reads only the legacy `ga-kiro-auth` file.
   Task 5.1 ignores that file and never deletes it, so it survives the
   upgrade. Sign-ins completed on 0.17.1 do not carry back; after a rollback,
   operators re-sign in on 0.16.1.

## Open Questions

Deferrable — do not change the deltas above or the task breakdown:

- Which new 0.17.1 config keys (if any) Ghostship adopts later
  (`subagent_stall_idle_secs` noise tuning, `agent.kas_auto_background`,
  `browser.windows.*`) — future tuning, not this upgrade.
- `agent.acp_failover` adoption if kiro-shaped backend refusals ever appear.
- `agent.codex_external_sandbox` lever when codex-acp#732 lands.
- Whether operator-host kiro-cli wiring (`ghostship setup`/`init`) should
  ever be retired — operator-machine concern, independent of the crew image.
