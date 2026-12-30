# Proposal

## Why

Upstream KiroCrew v0.17.1 is published as a stable release (2026-12-24,
digest-verified on GHCR) and Ghostship is pinned at 0.16.1. The upgrade is
not optional drift: v0.17.1 removes kiro-cli from the base image entirely —
every Kiro Agent chat now runs on Crew's own KAS engine — which kills the
kiro-cli device-flow login, the SQLite auth-row injection, and the DB seed
that Ghostship's kiro backend is built on; it also retires
`agent.subagent_max_turns` and changes the `/api/kiro-prerequisite` readiness
semantics that Ghostship's dispatch guard keys on. Upgrading now keeps the
crew on a supported gateway. This change is the planning plan for TRN-440
step 2; implementation follows a separate apply cycle.

Per Admiral steering (TRN-440), the plan now commits to the full adoption
path: replace kiro-cli everywhere Ghostship depends on it with the Kiro
agent backend on KAS. An api-key-only fallback is not the main path — the
device-code KAS sign-in (Builder ID / IAM Identity Center) is, with the API
key kept as a secondary method. The `agent.subagent_max_credits` 5000-credit
cap is ruled a non-issue and is out of this plan (no tasks, no decision
flag).

## What Changes

- **BREAKING** Bump the crew base-image pin from KiroCrew 0.16.1
  (`sha256:a7c5bc84…`) to the verified stable 0.17.1 multi-arch index digest
  `sha256:4036e27429a43685f096e509e44a0adf1bed8a2c7ddb34cd73e582c62ed2bce8`
  across `dependencies.yaml`, `crews/_base/admission/Containerfile`, and
  `transport/config.py` (the example config stays empty for auto-pin, and
  `bin/lib/install_main.py` only forwards the value); replace the now-dead "bundled Kiro CLI 2.37.1"
  label verification with `org.opencontainers.image.version`/`revision` checks
  plus a KAS-engine pin check (`acp/kas_pin.py` version + manifest sha256).
  Note ~+370 MB per image pull (the KAS bundle is now staged by default).
- **BREAKING — KAS backend adoption (replaces kiro-cli everywhere).**
  - **Login (replaces the kiro-cli device flow):** the kiro login routes keep
    their external contract (`POST /login/kiro/builder-id`,
    `POST /login/kiro/identity-center`, `GET /login/kiro`, launch
    `not_authenticated` + `login_url`/`code`) but internally drive the
    pinned-image login container's own KAS login HTTP API
    (`/api/kas-login/device`, `/poll`, `/profiles`, `/cancel`, owner-gated,
    minted via the existing `kirocrew token` cookie path) instead of PTY-
    scraping `kiro-cli login`. Provider mapping: builder-id → `builder_id`,
    identity-center → `idc` (start URL from the request or
    `KIRO_IDENTITY_PROVIDER`; region from the request, `KIRO_REGION`, or the start URL,
    which 0.17.1 derives for portal and GovCloud hosts). An IdC multi-profile sign-in
    answers `choose_profile`; the flow takes the first offered profile
    (parity with today's accept-the-default behavior) and records the
    profile's region/account with the credential.
  - **Credential storage:** a completed sign-in stores the KiroCrew KAS
    vault credential bundle (from `<data_home>/kas`) as the kiro profile's
    credential payload — replacing the `ga-kiro-auth` kiro-cli SQLite rows.
    Existing `ga-kiro-auth` data is dead on 0.17.1 crews; affected operators
    re-sign in once after the upgrade (documented migration).
  - **Injection:** a new stdin-delivered vault-injection script replaces
    `inject_auth.py`/`read_auth.py`: the stored vault bundle is installed
    into each crew's KiroCrew data home (`kas/`) at launch and propagated to
    running kiro crews on login completion without a restart (the gateway's
    identity-fingerprint check retires stale agents on the next turn).
  - **API-key path (secondary):** kept. `KIRO_API_KEY` injection is
    unchanged, and api-key-method kiro crews get
    `agent.kas_api_key_first: true` in their crew config so the injected key
    wins over any stale stored sign-in in the crew home (the 0.17.1
    entrypoint persists the key; `agent.kas_api_key_sign_in` defaults on).
  - **Seed retirement:** `crews/_base/graduation/seed_kiro_db.py`, its
    Containerfile step, and the `installation/crew-images` seed requirement
    are removed — the 0.17.1 image carries no kiro-cli and no kiro-cli
    SQLite DB; the gateway seeds its own data home at first run and the KAS
    vault is created lazily at sign-in.
  - **Dispatch readiness guard:** `transport/kiro_signin.py` stops reading
    the `authenticated` field of `GET /api/kiro-prerequisite` (permanently
    blind to KAS sign-in on 0.17.1) and keys on the crew gateway's KAS
    sign-in state — `GET /api/kas-login` (`usable` for sign-in methods;
    credential-present check for api-key method) — with the existing
    `_AUTH_FAILURE_MARKERS` fail-closed path unchanged.
- Stop writing the retired `agent.subagent_max_turns` key
  (`transport/lifecycle.py:260-261,1291,1315`, the mirrored constant at
  `transport/server.py:433-434`); update `docs/configuration.md`. The new
  `agent.subagent_max_credits` cap is a non-issue per the Admiral — no
  policy task, no config change; the docs state the bounding model as fact.
- Update `docs/configuration.md` and `docs/architecture.md` for kiro-cli
  removal, the KAS-only engine, KAS sign-in/injection, and the new bounding
  model.
- Verify (no code change expected): sandbox seal patch anchors still match
  (already verified against v0.17.1 by research), codex headless flow under
  the new `mode=read-only` handling, claude project-settings consent gate in
  headless crews.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `auth/crew-login`: the kiro login endpoints keep their routes and response
  contract but run the KAS device-code sign-in through the login container's
  gateway API; the PTY device-details requirement is removed (nothing to
  scrape), and completion now stores/propagates the KAS vault bundle instead
  of kiro-cli SQLite auth rows.
- `auth/backend-login`: the first-time device auth flow, kiro auth state
  transitions, and kiro login-method-to-provider mapping move from kiro-cli
  flags to the KAS login API (`builder_id`/`idc`); the api-key scenario no
  longer involves SQLite injection and gains `agent.kas_api_key_first`.
- `auth/backend-credentials`: interactive kiro flows store the KAS vault
  credential bundle as the profile's credential (method tags unchanged);
  Identity Center still records start URL and region.
- `auth/crew-credentials`: kiro device-flow credentials are delivered to
  crews as the KAS sign-in vault (not CLI login state), and cross-crew reuse
  reads the stored vault bundle instead of `ga-kiro-auth` rows.
- `auth/secret-delivery`: the `inject_auth.py` stdin-delivery requirement is
  removed with the script and replaced by an equivalent stdin-only rule for
  the KAS vault injection script.
- `crew-lifecycle/backend`: the kiro backend is documented as running on
  KiroCrew's own KAS engine (no kiro-cli in the image), and launch
  authentication for kiro crews names the KAS sign-in flow. Backend names,
  registry values, and the `"backend": "kiro"` spawn spelling are unchanged
  (0.17.1 translates the stored/requested `"kiro"` to KAS at the boundary).
- `installation/crew-images`: the base-image pin requirement moves to the
  verified 0.17.1 digest with version/revision-label plus KAS-engine pin
  verification; the kiro-cli DB seed requirement is removed (the image
  carries neither kiro-cli nor its DB); the dispatch-readiness requirement
  keys on the KAS sign-in state instead of the prerequisite `authenticated`
  field.
- `crew-lifecycle/configuration`: the task-timeout/turn-limit requirement and
  the `subagent_max_turns` ceiling-documentation requirement change — the key
  is retired upstream, so the transport SHALL stop writing it and
  documentation SHALL describe the new bounding model (spawn `max_turns`,
  credit budget, deadline).
- `crew-lifecycle/memory-retrieval`: REMOVED requirement "DB seed schema unaffected by
  vector-similarity upgrade" (the seed script is deleted).
- `crew-lifecycle/governance`: the bounds-enforced numeric-fields requirement
  drops `subagent_max_turns` from the five bounded fields (five → four).

## Impact

- **Dependency pin + build**: `dependencies.yaml` (kirocrew component notes,
  review outcome), `crews/_base/admission/Containerfile:67` (`KC_BASE_IMAGE`
  default + stale kiro-cli notes at :26-65), `transport/config.py:362,587`,
  `config/ghostship.yaml.example:294`, `bin/lib/install_main.py:415,755-756`,
  `tests/unit/test_config.py:185` (pin assertion), `docs/architecture.md:15`
  and `docs/configuration.md:60` (digest text).
  Image pull grows ~370 MB (KAS bundle).
- **Login + credentials**: `transport/login.py` (`KiroLoginFlow` rewritten
  onto the KAS login API; PTY kiro-cli path removed),
  `transport/container_scripts/inject_auth.py` + `read_auth.py` (replaced by
  vault injection/extraction scripts), `transport/lifecycle.py` (`ga-kiro-auth`
  read/write, `_inject_auth`, `_read_auth_from_crew`, login-container helpers),
  `transport/server.py` (kiro login handlers' internals + user-facing
  messages), `transport/tools.py:1141` (api-key path kept; `kas_api_key_first`
  added to api-key crew configs).
- **Seed removal**: `crews/_base/graduation/seed_kiro_db.py`,
  `crews/_base/graduation/Containerfile` seed step,
  `crews/_base/admission/Containerfile:26-66` notes,
  `tests/unit/test_seed_kiro_db.py`, and the `RELEASING.md:90` release-checklist
  row that names the seed script and Kiro CLI.
- **Uninstall**: `bin/uninstall.sh` and `tests/unit/test_uninstall.py`. The
  legacy `ga-kiro-auth` file and its `--purge-auth` behavior stay unchanged
  (the file is ignored on 0.17.1 and kept for rollback).
- **Unverified assumptions**: five assumptions from the research notes gate
  implementation (tasks section 0), including refresh-token behavior for a
  vault shared across crews.
- **Transport guard**: `transport/kiro_signin.py` (readiness signal),
  `transport/lifecycle.py:260-261,1291,1315`, `transport/server.py:433-434`,
  orientation text in `transport/captain.py:59`, and the comment sweep in task 7.2.
- **Docs**: `docs/configuration.md`, `docs/architecture.md`, `docs/troubleshooting.md`,
  `docs/dependencies.md`.
- **Tests**: `tests/unit/test_kiro_signin.py` (rewritten for the KAS
  signal), login-flow tests for the new KAS API driver, tests asserting the
  `subagent_max_turns` write, `tests/unit/test_credentials_routes.py` (legacy kiro paths),
  `tests/unit/test_config.py` (pin digest), `tests/unit/test_uninstall.py` (unchanged behavior),
  the seed schema test;
  `tests/unit/test_sandbox_seal_patch.py` expected unchanged (anchors
  verified compatible).
- **No change needed**: `crews/spec-ops/patch_sandbox_seal.py` (anchors match
  v0.17.1 exactly, verified by research), spawn-body contract (`"backend":
  "kiro"` is translated to KAS upstream; all other fields untouched),
  token-auth gate, `hooks.auto_approve_subagent_spawn` workaround at
  `transport/lifecycle.py:1413`, `auth/credential-profiles` and
  `auth/launch-profile-selection` contracts (payload-opaque; the device
  flow survives as the KAS device-code flow — see design.md).
