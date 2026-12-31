# Design

## Context

See proposal.md — Why. Constraints that shape the approach:

- The codex CLI (0.172.0, pinned via `@agentclientprotocol/codex-acp@2.13.0`
  in `crews/spec-ops/toolchains/codex.sh`) and the KiroCrew base image are
  upstream; neither can be modified.
- Ghostship already writes the crew's `$CODEX_HOME/config.toml` at launch and
  on restart/wake via `_seed_codex_api_key` (`transport/launcher.py`), using a
  `podman exec` + stdin script that writes the file when absent and otherwise
  **validates only** — refusing ("Managed Codex route configuration changed")
  when a managed key or the provider block differs from what the transport
  would install.
- codex 0.172.0 supports `model_catalog_json = "<path>"`: a local JSON catalog
  (`ModelsResponse` = `{"models": [ModelInfo, ...]}`) that **replaces the
  bundled catalog for the process**. Models resolved from it carry
  `ModelOrigin::ExplicitConfig`; the "Model metadata ... not found" warning
  fires only for `ModelOrigin::Synthetic`. Verified against the tag source and
  by PoC in the spec-ops image (`codex debug models` reports the configured
  entry).
- The synthetic fallback (`model_info_from_slug`) is the behavior crews run
  today: generic `BASE_INSTRUCTIONS` (the 20.9 KB `prompt.md` vendored inside
  codex as `codex-rs/models-manager/prompt.md`), 272k context window, byte
  truncation at 10,000, no reasoning levels, `unified_exec` shell, no
  apply-patch tool type, text+image input modalities.
- Serving truth: M5 llama-swap runs Qwen4-35B-A3B UD-Q4_K_XL with
  `--ctx-size 524288`; LiteLLM (`mac/m1/router/config.yaml`) aliases
  `qwen4` → `qwen4-35b-a3b-q4` with `max_input_tokens: 519920`,
  `max_output_tokens: 4096`, `drop_params: true`.
- The transport image copies the whole `transport/` tree (`COPY . /app/`), so
  an asset under `transport/` ships automatically and is covered by the
  transport source hash.
- Injection only ever happens on the custom-route path: both
  `_seed_codex_api_key` call sites run for codex `api-key` credentials with a
  resolved `route.base_url`. Native-route codex crews never reach it.

## Goals / Non-Goals

**Goals:**

- Codex crews whose effective model slug has a curated catalog entry resolve
  real metadata: no synthetic-fallback warning, context window matching the
  serving configuration.
- Behavior identical to today for every crew that does not match a curated
  slug, and for all non-codex backends.
- Existing crews pick the catalog up on their next restart/wake without
  operator intervention, and drifted crew state is refused rather than
  silently overwritten.
- Schema drift in the codex catalog format fails closed when the codex-acp pin
  changes.

**Non-Goals:**

- Changing the codex-acp/codex pins, the KiroCrew image, LiteLLM config, or
  any deployed ghostship.yaml (supply profile keeps `model.default: qwen4`).
- A general operator-facing "custom model catalog" configuration surface.
  The catalog is a curated transport asset, not operator config.
- Enabling vision/image input for qwen4 through the catalog. The synthetic
  fallback already advertises text+image modalities (Qwen4 has a vision
  projector on M5), so mirroring the fallback keeps image input exactly as
  available as today — no new capability, no removal.
- Fixing the same class of warning for the claude backend (its supply alias
  routing is a separate LiteLLM-side workaround, claude-agent-acp#762).

## Decisions

### D1: `model_catalog_json` over the alternatives

- **Chosen:** ship a curated catalog JSON asset with the transport, write it
  into the crew's `CODEX_HOME` at seed time, and add
  `model_catalog_json = "<codex-home>/ghostship-model-catalog.json"` to the
  managed config. File-based, offline, no runtime dependency, and it uses the
  same exec-stdin mechanism the managed config already uses.
- **Rejected — `[model_providers.*].model_catalog_url`:** requires an HTTP
  endpoint serving the codex-native catalog format; LiteLLM serves OpenAI
  `/v1/models` shape (`{"data": [...]}`), not `{"models": [ModelInfo...]}`, so
  ghostship would have to stand up its own authenticated endpoint — a runtime
  network dependency for static data.
- **Rejected — LiteLLM alias to a codex-known slug (e.g. `gpt-6-luna`):**
  silences the warning with zero ghostship code, but codex would apply
  GPT-6 metadata (500k window, reasoning tiers, tool modes) to a Qwen model,
  and the agent misreports its own identity. The LiteLLM router already
  aliases `claude-haiku-5-5` → qwen4 for the claude backend out of ACP
  discovery necessity (claude-agent-acp#762); codex has no such necessity.
- **Rejected — `model_context_window` alone:** config overrides are applied
  *after* origin assignment (`construct_model_info` in
  `codex-rs/models-manager/src/manager.rs`), so origin stays `Synthetic` and
  the warning still fires. It would fix the window but not the warning.

### D2: Catalog content mirrors the synthetic fallback, except context

The catalog entry reproduces `model_info_from_slug` field-for-field — same
instructions source, byte truncation at 10,000, `unified_exec`, no reasoning
levels, no apply-patch type, text+image input, priority as in the fallback —
with two deliberate deviations, the context window (below) and picker
visibility (justified under the rationale) — changing only:

- `context_window` / `max_context_window`: **519920** (LiteLLM
  `max_input_tokens` for the `qwen4` alias, i.e. the 524288-token M5 slot less
  272 template headroom less 4096 output). This is the intended behavioral
  change: codex compaction budgeting finally matches what the endpoint accepts
  instead of a conservative 272k guess.
- `display_name` / `description`: human-readable ("Qwen4 35B A3B"), cosmetic.

Rationale: the smallest possible behavioral delta. Anything else the entry
claims (tool modes, reasoning presets, vision) would change agent behavior
under the banner of a warning fix.

One field must deliberately deviate: `visibility` is `"list"`, not the
fallback's `"none"`. codex-acp's `newSession` lists models through codex's
`listModels` RPC and refuses an empty result, and codex only returns
picker-visible entries (`show_in_picker: visibility == List`). The synthetic
fallback never passes through catalog listing, so its `visibility: None` is
irrelevant there — but a catalog entry with `visibility: "none"` makes the
crew's only model invisible and every session fails with "Codex did not
return any models" (caught in corsair verification, 2026-12-31). The unit
asset-shape test pins `visibility: "list"` for this reason.

`base_instructions` is required by the catalog parser (an entry must carry
`base_instructions` or `model_messages.instructions_template`). The synthetic
fallback uses codex's vendored `prompt.md` (Apache-2.0); the curated entry
vendors the same text from the pinned codex version
(`codex-rs/models-manager/prompt.md` at tag `rust-v0.172.0`) so crews see
identical instructions to today. The vendored copy lives beside the catalog
asset with an attribution note. When the codex-acp pin is bumped, the fixture
test (D4) flags that the vendored prompt must be re-checked against the new
tag.

### D3: Slug-gated injection inside the existing seed path

`_seed_codex_api_key` learns the curated catalog (a slug → entry mapping
loaded from the asset). When `route.model_default` matches a curated slug, it
also writes the catalog file and adds `model_catalog_json` to the managed
config; otherwise both steps are skipped entirely and the crew receives
byte-identical configuration to today. Gating on the effective model slug
means a transport with the asset still behaves exactly as before for
`gpt-6-luna`-style bundled slugs and for native-route crews.

The catalog file path is fixed inside `CODEX_HOME`
(`ghostship-model-catalog.json`), matching how the managed config path is
derived. The whole `ModelsResponse` document is written (single entry today;
the format allows more without code changes).

### D4: Drift protection — merge-add for the new key, refuse on conflict

The inline `write_config` script currently validates-only once `config.toml`
exists. Adding `model_catalog_json` to the strict refusal key list would break
every existing codex crew on its next restart (key absent from the crew's
file ≠ expected). The script therefore distinguishes:

- **Missing managed key** (`model_catalog_json` absent from the crew's config,
  catalog file absent): add it — rewrite `config.toml` preserving all existing
  keys, and write the catalog file. This is the migration path for crews
  launched before this change.
- **Conflicting managed state** (key present with a different value, or catalog
  file present with different content): refuse with the existing
  "Managed Codex route configuration changed" error class. Consistent with how
  `config.toml` already treats operator edits; a crew that diverges is surfaced
  to the operator, not silently repaired.

The catalog file is only ever written when absent, so the conflict rule is
observable and testable without a running codex.

### D5: Schema drift fails closed via the image-backed lane

The catalog JSON must parse as `ModelsResponse` for the codex version in the
image. Unit tests cover gating, merge-add, and refusal logic against a fake
podman. The schema check runs where the real codex binary exists: the
podman-integration lane builds `localhost/spec-ops:latest`, so a task there
runs `codex debug models` in a throwaway container with the shipped asset and
the managed config shape, asserting the `qwen4` entry resolves with the
configured context window (the PoC command, productized). A codex-acp pin bump
that changes the catalog schema fails this lane, mirroring how TRN-441's
boundary patch fails closed on upstream text change.

### D6: Curated asset location and provenance

The catalog asset ships under `transport/` (e.g.
`transport/data/codex_model_catalog.json`) so the existing `COPY . /app/` picks
it up with no Containerfile change, and the transport source hash covers it.
The vendored instructions text ships beside it
(`transport/data/codex_base_instructions.md`) with an attribution header
naming `openai/codex` at tag `rust-v0.172.0` (Apache-2.0). Provenance of the
context-window numbers (M5 `--ctx-size`, LiteLLM `model_info`) is recorded in
this design and in a comment-adjacent README next to the asset, since JSON
cannot carry comments and stray keys in the catalog document are best avoided.

If the serving configuration changes (new M5 slot size, different LiteLLM
limits), the asset is updated in a normal commit — there is no runtime
discovery, by design (D1).

## Risks / Trade-offs

- **Catalog replaces the bundled catalog for the process.** With a
  qwen4-only catalog, any other slug the session resolves (e.g. an internal
  review model) falls back to synthetic instead of bundled metadata. Accepted:
  codex crew sessions are model-pinned by the managed config, no ACP-driven
  flow in the stack references other slugs, and the pre-change behavior for
  those slugs was synthetic anyway (they were never in play). If a future
  codex version grows an internal dependency on another slug, the fixture
  test (D5) surfaces it.
- **Vendored 20.9 KB instructions text drifts from upstream.** Accepted: it is
  a snapshot of the pinned codex version, re-checked on pin bumps via D5. The
  alternative (shorter custom instructions) would change agent behavior for
  every codex crew, which is out of scope for a warning fix.
- **519920 is a hand-carried number.** It duplicates LiteLLM/M5 configuration
  that lives in adjutant. If those change, crews compact against a stale
  window until the asset is updated. Mitigation: provenance recorded (D6); the
  delta is bounded (a slot resize moves the compaction threshold, not
  correctness — requests beyond the limit still fail loudly at the endpoint).
- **Merge-add changes validate-only semantics.** The inline script gains a
  rewrite path for the missing-key case. Contained: it only ever adds
  `model_catalog_json` (and writes the catalog file when absent); every other
  key keeps refuse-on-conflict behavior. Conflict cases are unit-tested.
- **Existing crews migrate on restart, not immediately.** A running crew keeps
  its synthetic metadata until its next restart/wake. Accepted: no forced
  disruption of production crews for a warning fix; the e2e/verification
  covers a restarted crew.
