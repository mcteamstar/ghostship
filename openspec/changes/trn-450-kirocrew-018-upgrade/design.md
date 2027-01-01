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
- KAS engine pin unchanged between v0.17.1 and v0.18.0
  (`src/kiro_crew/acp/kas_pin.py`: `0.66.179-node22.23.4`), so the sign-in
  wire protocol the ghostship KAS login flow targets should be unaffected.
- The Codex container-boundary patch (TRN-441) fails closed: its expected
  upstream blocks must each match exactly once or the admission build stops.
  Upstream text moves between minor versions often enough that the 0.17.x
  port was needed once already.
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
  claude turn, codex shell without nested sandbox.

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

### D3: No feature adoption; interactions recorded, not acted on

0.18.0 changes several behaviors ghostship crews run under. This change
evaluates and records them; it does not configure around them unless a smoke
test shows a concrete breakage (then the fix is discussed, not assumed):

- **30 s dashboard approval timeout** (`agent.tool_approval_timeout_secs`,
  new): the agent continues with other work while an approval pends. Crew
  approval flows go through ghostship's own steer/dashboard paths — confirm
  no dispatch or steer semantics depend on an approval blocking indefinitely.
- **Fixed 2 h background-command cap**: applies to backgrounded commands in
  chats. Carrier sets `crew.subagent_timeout_secs: 10800` (3 h) for subagent
  runs — confirm the cap does not silently bound task execution itself.
- **Background long-chat summarization** (on by default; needs a model that
  reads ≥400k tokens and Auto-Compact Threshold ≥50%): claude-backend crews
  alias to qwen4 (519,920 input tokens) via LiteLLM, so they may qualify.
  Assess credit/latency impact on M5 and whether crew configs should disable
  it; decide from evidence, recorded in `dependencies.yaml`.
- **MCP "Always allow" defaults and import-off behavior**: applies to servers
  added through the MCP page and to restored/imported crews. Ghostship stages
  its MCP catalogue per persona with `enabled: true` keys and disables MCP
  backend sharing — confirm the academy-staged catalogue activates as before.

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

- **Upstream text moved and the patch needs a port** — expected, handled by
  D2; the fail-closed build means a missed change cannot ship silently.
- **Approval/timeout behavior changes break crew flows** — the 30 s timeout
  and the 2 h cap are new; smoke tests cover dispatch/steer and a long-running
  task shape. If a breakage appears, it is reported and fixed as its own
  scoped change rather than expanded here.
- **Background summarization spends credits silently** — on by default
  upstream; D3 requires an evidence-based adopt/disable decision before the
  pin ships to carrier.
- **MCP activation drift** — academy-staged catalogue behavior is asserted in
  verification (task 1.4); a regression would show as personas missing MCP
  tools on a fresh crew smoke.
