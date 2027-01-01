# Design

## Context

See proposal.md — Why. Constraints and starting state:

- Current pin: KiroCrew 0.17.1 multi-arch index
  `sha256:4036e27429a43685f096e509e44a0adf1bed8a2c7ddb34cd73e582c62ed2bce8`
  (TRN-440), recorded in four surfaces: admission `Containerfile` ARG,
  install config default (`bin/lib/install_main.py`, `yaml_config.py`),
  `config/ghostship.yaml.example` comment, `dependencies.yaml`.
- Target: GHCR tag `0.18.0` (no `v` prefix), index
  `sha256:b00e76c4f53cbbcd644746a1e9ac18aa64cab43ac6089fe50ac095ba605985ff`,
  amd64 `sha256:3d5388c6dc8474898d3b53274b72d42f154805bbf6b3b4945459c340626d15ff`,
  arm64 `sha256:05a5a9522df4fb65c1df97d0552f6f0f692a0e7e1aeeca1eaa50bf1de8b74ae5`.
- Provenance: GHCR resolves tag `0.18.0` to the index and amd64 digests above.
  The image's `org.opencontainers.image.revision` label is
  `8efb4c3b1596824e3b430e2a60f5bc469434df18`, the v0.18.0 tag commit. arm64 is
  not yet checked.
- KAS engine pin unchanged between v0.17.1 and v0.18.0
  (`src/kiro_crew/acp/kas_pin.py`: `0.66.179-node22.23.4`), so the sign-in
  wire protocol the ghostship KAS login flow targets is unchanged. Checked
  against the v0.18.0 source.
- The Codex container-boundary patch (TRN-441) fails closed: its expected
  upstream blocks must each match exactly once or the admission build stops.
  Upstream text moves between minor versions often enough that the 0.17.x
  port was needed once already. For 0.18.0 the check found two moved anchors
  (D2), and the build fails until they are ported.
- `installation/crew-images` "New KiroCrew gateway modes are adoption-gated":
  ghostship changes gateway startup or API paths only when compatibility
  passes and a concrete operational benefit is demonstrated.

## Goals / Non-Goals

**Goals:**

- The new-crew base image pin tracks verified KiroCrew 0.18.0 across all four
  surfaces in one change, with digests and verification evidence recorded in
  `dependencies.yaml`.
- The Codex boundary patch is re-verified (and re-ported if upstream text
  moved) against 0.18.0, keeping fail-closed build behavior.
- The ghostship-facing contracts are confirmed on 0.18.0: `/api/spawn`
  (backend field, member slots), `/api/kas-login` routes, the config schema
  keys ghostship writes, and MCP activation semantics for the academy-staged
  catalogue.
- Fresh-crew smoke coverage: Kiro Identity Center sign-in + turn, codex turn,
  claude turn, codex shell without nested sandbox, dispatch and steer on a
  spawn, and a forced approval inside a spawn.

**Non-Goals:**

- Adopting any new 0.18.0 feature: webhooks, "come back later" check-ins,
  computer use, settings restore, the extended Crew API, Ask Kiro Crew.
- Changing gateway startup, API paths, or crew config beyond what 0.18.0
  compatibility requires.
- Recreating or evacuating production crews — existing carrier crews keep
  their current image until an operator recreates them.

## Decisions

### D1: Pin the immutable multi-arch index digest

The pin uses the 0.18.0 index digest, never the floating `0.18.0` tag, per
the existing "pin prefers an immutable reference" requirement. Per-arch
digests are recorded in `dependencies.yaml` alongside the index, matching the
TRN-440 record shape.

### D2: Re-verify the boundary patch by extraction, not by eye

The patch's expected blocks are re-derived from the v0.18.0 upstream source
(the same files TRN-441 pinned: codex sandbox floor, permission mode,
preferred-mode documentation, known-limitations block). If any block moved,
the patch script and the `tests/unit/fixtures/kirocrew-*-codex-blocks.json`
fixture are updated from the extracted text — never hand-typed — and the
fixture file is renamed to the new base version. The fail-closed contract
(each block matches exactly once, or the build fails naming the patch) is
unchanged. The requirement's normative text is version-agnostic, so no spec
delta is proposed for it; if re-porting reveals a spec-level behavior change,
a delta is added to this change then.

For 0.18.0 the check found two moved blocks: `ORIGINAL_PREFERRED_DOC` (the
preferred-mode comment) and `ORIGINAL_LIMITATION` (the Codex notice text). Both
are documentation or notice text. The three anchors that set behavior still
match: the tool-gate floor, the required `agent-full-access` mode, and the
preferred-mode line. So the floor is unchanged, and no spec delta is needed.

### D3: No feature adoption; interactions recorded, not acted on

0.18.0 changes several behaviors ghostship crews run under. This change
evaluates and records them; it does not configure around them unless a smoke
test shows a concrete breakage (then the fix is discussed, not assumed).
Findings below come from the v0.18.0 release notes and source:

- **Approval waits.** The config default is still 600 s
  (`agent.tool_approval_timeout_secs`). In your own dashboard chat, the window
  is 30 s while the value stays at its default. Then the card stays open and
  the agent moves on. In 0.17.1 the prompt was declined after 600 s and the
  user was told to resend. Some sub-agent approvals expire after 10 minutes.
  Ghostship leaves `approval_mode` at its default `auto`, which the config does
  not define, so headless prompts may be rare. Confirm that no dispatch or steer
  depends on an approval blocking, and what a sub-agent approval does at expiry
  (tasks 1.6, 5.6).
- **2 h background-command limit.** The release notes say a background Kiro
  Agent command gets a stop request after 2 hours. The watchdog's 7200 s cap
  (`tool_stall_hard_cap_secs`) acts only on readings it cannot tie to live
  work, so it does not appear to bound a task itself. Carrier sets
  `crew.subagent_timeout_secs: 10800` (3 h) for subagent runs. Confirm with a
  command that runs past 2 hours (task 5.7).
- **Background compaction on by default.** Upstream scopes
  `session.background_compaction` (the model must read ≥400k tokens, and
  Auto-Compact Threshold must be ≥50%) to Kiro Agent dashboard chats, not cron
  chats. Claude and codex crews are outside that scope, so the qwen4 and M5
  analysis does not apply to them. It uses Kiro credits. Decide from evidence
  whether Kiro crews disable it, recorded in `dependencies.yaml` (tasks 1.5,
  5.8).
- **MCP "Always allow" defaults and import-off behavior**: applies to servers
  added through the MCP page and to restored or imported crews. Ghostship sets
  `enabled: true` on its staged servers itself (`transport/academy.py:612`), so
  these rules probably do not apply. Confirm the academy-staged catalogue
  activates on a fresh kiro crew (tasks 1.4, 5.1).
- **Spawn sender note.** `/api/spawn` runs a sender-note step before admission,
  and `/api/spawn/{id}/continue` runs it for a known run. The step returns 503
  when it cannot save a note, and it does nothing when nobody but the owner is
  involved. Confirm ghostship's internal calls pass, including a spawn with a
  closed or unknown `parent_session` (tasks 1.7, 5.5).
- **`spawn` validation errors** now include a `code` field. The change is
  additive.

### D4: Verification matrix

Per the RELEASING.md dependency-review table row for the KiroCrew base image
and the crew-images "release checks" scenario:

1. Image inspection: `org.opencontainers.image.version` / `.revision` labels
   report 0.18.0 + the upstream revision; KAS pin `0.66.179-node22.23.4`
   unchanged inside the built image.
2. Admission build passes the fail-closed patch check on 0.18.0 source.
3. Fresh kiro crew: Identity Center sign-in through `/api/kas-login`
   (device flow), then one Kiro turn.
4. Fresh codex crew: one turn; a shell command executes without the nested
   bubblewrap sandbox (patch behavior on the new base).
5. Fresh claude crew: one turn (LiteLLM alias path).
6. Unit suite + the codex model-catalog and codex-sandbox integration lanes.
7. Dispatch, steer, get, and continue on a ghostship spawn, including a closed
   or unknown `parent_session` (task 5.5).
8. Forced approval inside a spawned run, with the window and outcome recorded
   (task 5.6).
9. Background command past 2 hours in a fresh kiro crew (task 5.7).
10. Long Kiro chat past the compaction threshold, with its credit cost recorded
    (task 5.8).

### D5: Rollback

Restore `KC_BASE_IMAGE` to the 0.17.1 index digest
`sha256:4036e27429a43685f096e509e44a0adf1bed8a2c7ddb34cd73e582c62ed2bce8`,
rebuild, and verify a Kiro sign-in and one turn on a fresh crew — the
rollback path already recorded in `dependencies.yaml`.

### D6: Deployment order

Corsair (dev, disposable) first through the full verification matrix; carrier
only after explicit operator approval, via the adjutant submodule bump +
`deploy.sh starport` flow. Existing carrier crews are untouched by the deploy
and adopt the new image only when recreated.

## Risks / Trade-offs

- **Upstream text moved and the patch needs a port.** Confirmed for 0.18.0:
  two anchors moved (D2). The fail-closed build means the port is required
  before the pin can ship.
- **Approval and 2 h limit changes break crew flows.** The 30 s window and the
  2 h limit are new. Smoke tests 5.5 to 5.7 cover dispatch, steer, a forced
  approval, and a background command past 2 hours. If a breakage appears, it is
  reported and fixed as its own scoped change rather than expanded here.
- **Background compaction spends credits silently.** On by default for Kiro
  Agent dashboard chats. D3 requires an evidence-based adopt or disable decision
  before the pin ships to carrier.
- **MCP activation drift** — academy-staged catalogue behavior is asserted in
  verification (task 1.4); a regression would show as personas missing MCP
  tools on a fresh crew smoke.
- **Owner spawns refused by the sender-note step.** If that step refused owner
  spawns, dispatch would stop. Task 5.5 covers it before carrier.
- **Plan-duration key has no reader.** The transport sets
  `orchestrator.max_plan_duration_seconds`, but neither 0.17.1 nor 0.18.0 reads
  it. This predates 0.18.0. Task 1.3 decides what to do.
