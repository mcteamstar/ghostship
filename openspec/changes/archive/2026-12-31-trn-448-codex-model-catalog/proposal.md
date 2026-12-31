# Proposal

## Why

Codex-backend crews on the `supply` profile run the local `qwen4` model, which is
not in the model catalog bundled with codex 0.172.0 (pinned via
`@agentclientprotocol/codex-acp@2.13.0`). Codex therefore resolves synthetic
fallback metadata for every run — a generic 272k-token window and default tool
presets — and prints `Model metadata for 'qwen4' not found. Defaulting to fallback
metadata; this can degrade performance and cause issues.` on every task (TRN-448).
The real deployment serves a 524,288-token slot with LiteLLM advertising 519,920
input tokens, so the fallback both under-reports context (earlier compaction than
necessary) and applies reasoning/tool presets the model was never tuned for.

Neither the KiroCrew image nor the codex CLI can be modified, but ghostship
already writes the codex `config.toml` inside each crew's `CODEX_HOME` at launch
(`_seed_codex_api_key` in `transport/launcher.py`), and codex 0.172.0 supports
`model_catalog_json` — a local catalog file that replaces the bundled catalog and
resolves matching slugs with `ExplicitConfig` origin instead of `Synthetic`.
Verified by proof-of-concept in the spec-ops image: a minimal hand-written
`qwen4` entry parses and `codex debug models` reports the configured context
window.

## What Changes

- The transport writes a model-catalog JSON file into the codex crew's `CODEX_HOME`
  at launch, alongside the existing managed `config.toml`, and adds
  `model_catalog_json` to that config.
- The shipped catalog carries a curated entry for `qwen4` with metadata matching
  the M5/LiteLLM serving configuration (519,920 input tokens; 4,096 output;
  no reasoning tiers; shell tooling; freeform apply-patch).
- Injection is slug-gated: when a codex crew's effective model slug has no
  curated entry, behavior is unchanged (codex falls back to its bundled catalog
  and, for unknown slugs, to synthetic metadata as today).
- The existing managed-config drift check is extended to treat the new key and
  the catalog file as managed state: a crew missing them gets a merge-add
  migration on its next restart, while conflicting values are refused the same
  way a changed provider block is refused today.
- A schema fixture test pins the catalog JSON against the codex version bundled
  by the pinned codex-acp release, failing closed when that pin changes —
  mirroring the TRN-441 boundary-patch approach.

Not changing: the KiroCrew image, the codex-acp/codex pins, LiteLLM config, the
`supply` profile's `model.default: qwen4`, or any carrier/corsair config. This is
transport code only.

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

- `crew-lifecycle/backend`: new requirement — codex crews whose effective model
  slug has a curated catalog entry receive that entry via `model_catalog_json`
  injected at launch, with drift protection and unchanged behavior for slugs
  without an entry.

## Impact

- `transport/launcher.py` — catalog file write, managed-config key, drift check.
- New repo asset: the curated catalog JSON (e.g. under `transport/` or a data
  directory colocated with the code that ships it into crews).
- Tests: unit coverage for injection, gating, and drift refusal; schema fixture
  pinned to codex-acp 2.13.0 / codex 0.172.0.
- Runtime effect: existing codex crews pick the catalog up on their next
  restart/wake (managed config is re-applied then); no image rebuild required.
- Documentation: `docs/` note where managed codex config is described, if any
  surfaces the config contents to operators.
