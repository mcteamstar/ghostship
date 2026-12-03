# Tasks

## 1. Verify the release candidate

- [x] 1.1 Resolve the stable v0.14.1 OCI index and amd64/arm64 manifest digests; inspect image labels and bundled Kiro CLI versions, and review the tagged changes that affect Ghostship's enabled paths. Record exact evidence on TRN-384.
- [ ] 1.2 Initialize the candidate Kiro CLI database on both architectures and compare migrations, tables, and indexes with `seed_kiro_db.py`; update the seed only if the schema differs, then run `pytest tests/unit/test_seed_kiro_db.py` and auth-injection checks against each candidate.
- [ ] 1.3 On disposable crews, test the headless gateway and Crew API across startup, proxy, authentication, health, dispatch, streaming, approvals, and persistent conversations. Recheck 0.14.1 startup readiness and MCP broker restart/session continuity, including the previous Corsair wake-auth failure without refreshing stale host credentials. Compare startup time, idle memory, and exposed endpoints; verify MCP backend sharing is disabled and Playwright is direct; review credential and memory behavior; add regression checks for required config and record the adopt-or-retain decision.

## 2. Pin the image and refresh release records

- [ ] 2.1 Update the verified 0.14.1 digest and metadata in `crews/_base/admission/Containerfile` and `transport/config.py`; explicitly disable KiroCrew MCP backend sharing and keep Playwright direct; verify both defaults resolve to the same digest, explicit `KC_BASE_IMAGE` overrides still work, and focused config/login tests pass.
- [x] 2.2 Update `dependencies.yaml`, runtime/configuration documentation, and the current changelog with the verified digest, CLI version, schema result, runtime-default decisions, and validation limits; verify `python3 scripts/dependency_check.py validate` passes and documented values match the pin.

## 3. Build and validate Ghostship behavior

- [x] 3.1 Build the candidate crew image on Corsair; inspect its base digest, architecture, and bundled CLI version before running behavior checks. Carrier is outside this Corsair deployment.
- [ ] 3.2 Deploy the 0.14.1 transport and candidate crew image to Corsair; validate a disposable fresh crew for startup, authentication, dispatch/pickup, member-thread continuity, stop/wake/resume, MCP broker restart/session continuity, and persistent data. Verify access boundaries and rollback compatibility with disposable home data, leaving existing crews and volumes untouched.
  - [x] 3.2.1 On 2026-12-03, ran `./install.sh` on Corsair; the transport health check passed. A fresh disposable `spec-ops` crew started on KiroCrew 0.14.1 and reported Kiro sign-in healthy; a headless Ghost dispatch and pickup completed.
  - [x] 3.2.2 The fresh crew's effective `config.local.json` had `mcp_gateway.enabled: false` and `mcp_gateway.stub_overrides.playwright: false`. Its Kiro MCP settings exposed Playwright directly through `npx @playwright/mcp@latest`; the crew MCP config had no registered servers. A live Playwright MCP navigation and accessibility snapshot returned the expected page title and level-one heading.
  - [ ] 3.2.3 Verify member-thread continuity, stop/wake/resume, MCP broker restart/session continuity, persistent data, access boundaries, and rollback compatibility with disposable home data.
- [ ] 3.3 Run relevant unit, integration, and Corsair live E2E suites; record commands, outcomes, unavailable backend coverage, and a state-compatible rollback path on TRN-384. Do not claim Carrier validation or alter Carrier as part of this Corsair-only rollout.
  - [x] Focused regression: `.venv/bin/python -m pytest tests/unit/test_lifecycle.py -q` — 91 passed (2026-12-03).
  - [ ] Run the remaining relevant unit, integration, and Corsair live E2E suites; record unavailable backend coverage and the state-compatible rollback path.

## Workflow follow-up

- Sync the verified `installation/crew-images` delta and archive the change after implementation review.
