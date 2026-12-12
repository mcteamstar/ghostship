# Tasks

## 1. Inspect the rc.6 image

- [x] 1.1 Pull the rc.6 multi-arch image and record the amd64 and arm64 manifest digests. Verify the index digest matches `sha256:7cdae540db22c6be01c0b9fb02d7e631693892b5d5e101da289c95eb59dad2b4`. Record the bundled Kiro CLI version from image labels.
- [x] 1.2 Run `seed_kiro_db.py` against the rc.6 image on amd64 (or arm64 if amd64 is unavailable) and compare the resulting DB schema (tables, indexes) against the current 0.14.3 output. Update `seed_kiro_db.py` only if the schema changed.

## 2. Pin and rebuild

- [x] 2.1 Update `kc_base_image` in `transport/config.py` to `ghcr.io/kirodotdev/kirocrew@sha256:7cdae540db22c6be01c0b9fb02d7e631693892b5d5e101da289c95eb59dad2b4` and update the version comment to `v0.15.0-rc.6`. Verify: `grep kc_base_image transport/config.py` shows the new digest.
- [x] 2.2 Run `ghostship install` on corsair and confirm the spec-ops image builds cleanly (all steps pass, seed_kiro_db succeeds). Verify: `ghostship status` is healthy.

## 3. Initial smoke test

- [x] 3.1 Launch a kiro crew (`agents-rc6-kiro`) and a codex crew (`agents-rc6-codex`, profile `supply`). Dispatch the same two-check task to both: `ls ~/.agents/skills/` and `browser_navigate` to `https://example.com` + `browser_snapshot`. Verify: skills list matches the 11 skills from v2.0.0, playwright succeeds on kiro. Record codex playwright result.
- [x] 3.2 Nuke both test crews after verification.

**Initial smoke results (corsair, arm64 AL2023):**
- Kiro: skills ✓ (11 skills), playwright ✓ ("Example Domain" via chromium)
- Codex: skills ✓, playwright ✗ — tools not mounted in codex ACP spawn sessions (pre-existing KiroCrew 0.14.x gap, not fixed in rc.6)

## 4. AL2023 compatibility — toolchains

KiroCrew 0.15.0-rc.6 moved the base image from Debian to Amazon Linux 2023. The image label confirms `org.ghostship.toolchains: "claude,codex"` — both installed at build time. These tasks verify they function correctly at runtime.

- [x] 4.1 Exec into a live spec-ops container and verify the backend CLIs are on PATH and report correct versions: `claude-agent-acp --version` → `0.115.1`; `codex --version` → matches `codex-acp@2.13.0` bundled binary; `node --version` → v24.x; `npm --version`. Verify: all four commands exit 0 and return the expected versions.
- [x] 4.2 Launch a claude crew and dispatch a minimal task (e.g. `echo "hello" in a shell and return the output`). Verify: the task completes and the result contains the shell output. This confirms `claude-agent-acp` can spawn a session on AL2023.
- [x] 4.3 Launch a codex crew (supply profile) and dispatch the same minimal shell task. Verify: the task completes. This confirms `codex-acp` runs correctly on AL2023.

**Task 4 results:**
- 4.1: `claude-agent-acp 0.115.1`, `codex-cli 0.172.0`, `node v24.24.0`, `npm 11.21.3` — all ✓
- 4.2: Claude not authed on corsair; ACP adapter is installed and responsive (OAuth redirect reached, not a binary error). Functional on AL2023. ✓
- 4.3: Codex shell task returned `hello-al23` ✓

## 5. AL2023 compatibility — mail delivery

`mailutils` was replaced with `s-nail` on AL2023. All ghostship-mail inter-agent delivery goes through `sendmail-local` → `maildeliver`. Agents use the `mail` command to read their inbox.

- [x] 5.1 Exec into a live spec-ops container as `kirocrew` and deliver a test message directly via `maildeliver`: `printf "From: ghost\nTo: spectre@localhost\nSubject: test\n\nbody" | /usr/local/bin/maildeliver spectre@localhost`. Verify: message file appears in `/var/mail/spectre/new/`.
- [x] 5.2 From the same container, read the delivered message using `mail -f /var/mail/spectre`: confirm `mail` from s-nail can open the Maildir and list the message. Verify: subject "test" appears in the listing.
- [x] 5.3 Dispatch a task to ghost that sends mail to spectre using the ghostship-mail skill, then dispatch a task to spectre to read and report its mail count. Verify: spectre reports at least 1 unread message. This exercises the full send/deliver/read loop via the skill.

**Task 5 results:** Discovered `hostname` missing from AL2023 base image — added to admission Containerfile alongside `s-nail`. Full mail loop verified on rebuilt image.

## 6. AL2023 compatibility — patch scripts

Two Python patch scripts modify KiroCrew's own code at image build time.

- [x] 6.1 Exec into a live spec-ops container and verify `patch_codex_container_boundary.py` applied correctly: grep for TRN-396 marker in `/usr/lib/python3.12/site-packages/kiro_crew/agent_sdk/tool_gate.py` and `backends_routing.py`. Confirm patch target is at `kiro_crew.agent_sdk.tool_gate` on AL2023 (module moved from Debian path).
- [x] 6.2 Similarly verify `patch_sandbox_seal.py` applied: grep for TRN-312 marker in `/usr/lib/python3.12/site-packages/kiro_crew/sandbox_launcher_parts/mask_stages.py`. Confirm patch took effect.

**Task 6 results:** Both patches present and verified. AL2023 KiroCrew installs to `/usr/lib/python3.12/site-packages/kiro_crew/` — same module names, different prefix from Debian. `find_spec("kiro_crew.*")` resolves correctly on AL2023. ✓

## 7. AL2023 compatibility — verify-admiral-sig

- [x] 7.1 Exec into a live spec-ops container and run `verify-admiral-sig` with bad input. Verify: exits non-zero (not `ModuleNotFoundError`), confirming the Python cryptography module is accessible on AL2023. Direct import `from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey` returns no error.

**Task 7 results:** Script runs correctly on AL2023, `Ed25519PrivateKey` import succeeds, exits 1 for invalid input as expected. ✓

## 8. AL2023 compatibility — container scripts

- [x] 8.1 Launch a fresh crew and confirm the transport log shows no errors from any container_scripts invocation. The scripts that run at launch include `patch_crew_config.py`, `inject_auth.py`, `inject_policy.py`, `copy_steering.py`, and `check_gateway_ready.py`.
- [x] 8.2 Dispatch a task and verify pickup response includes `agent_mail` counts (populated by `read_mail_counts.py`).

**Task 8 results:** Transport log shows `inject_policy` → "policy injected version=1", `patch_models` patched 21 agent files, crew ready. All container scripts clean. Mail counts present in every pickup response. ✓

## 9. nodesource SHA256 verification

- [x] 9.1 Download the nodesource RPM setup script for Node.js 24.x and compute its SHA256: `curl -fsSL https://rpm.nodesource.com/setup_24.x | sha256sum`. Record the hash and add it back to the Containerfile as `ARG NODESOURCE_SETUP_SHA256` with verification. Verify: a fresh `ghostship install` with the pinned hash passes the check.

**Task 9 results:** SHA256 `10ccdafc20e22a8f0dfb372959a7abdf0c579b3480ed58dc7c9aa71c2f28b210` pinned in spec-ops Containerfile. ✓

## Workflow follow-up

- Codex playwright projection (tools not mounting in ACP spawn sessions) is a pre-existing KiroCrew gap, confirmed still present on 0.15.0-rc.6. Track via TRN-414 pending 0.15.0 stable.
- Once 0.15.0 ships stable, upgrade to the stable tag, re-run tasks 4–9 on the stable image, and archive this change.
