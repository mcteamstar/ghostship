# Codex model catalog data

Transport-shipped assets for the codex-backend model catalog (TRN-448).
`launcher.py::_seed_codex_api_key` installs `codex_model_catalog.json` into a
codex crew's `$CODEX_HOME` and points the managed `config.toml` at it via
`model_catalog_json`, but only when the crew's effective model slug has an
entry here.

## Files

| File | Purpose |
|---|---|
| `codex_model_catalog.json` | `ModelsResponse` catalog installed into codex crews (one entry per curated slug) |
| `codex_base_instructions.md` | The `base_instructions` text for entries; vendored from codex (see header) |

## Provenance — `qwen4` entry

Every number in the catalog entry traces to a deployment configuration outside
this repo. When any of these change, update the entry in the same spirit as a
dependency review (`RELEASING.md`):

- `context_window` / `max_context_window` = **519920**
  - M5 llama-swap slot: `--ctx-size 524288`
    (adjutant `mac/m5/swap/config.yaml`, model `qwen4-35b-a3b-q4`)
  - LiteLLM alias `qwen4` → `openai/qwen4-35b-a3b-q4` with
    `model_info.max_input_tokens: 519920`, `max_output_tokens: 4096`
    (adjutant `mac/m1/router/config.yaml`; 524288 − 272 chat-template
    headroom − 4096 output = 519920)
- All other fields mirror codex 0.172.0's synthetic fallback
  (`model_info_from_slug` in `codex-rs/models-manager/src/model_info.rs` at
  tag `rust-v0.172.0`), with two deliberate deviations: the context window
  above, and `visibility: "list"` instead of the fallback's `"none"`.
  codex-acp's `newSession` refuses an empty `listModels` result and codex only
  lists picker-visible entries, so a `"none"` entry makes every session fail
  with "Codex did not return any models". So the only behavioral change from
  installing the catalog is the context window codex budgets compaction
  against (plus the entry being listable, which the fallback never needed to
  be).
- `base_instructions` is `codex_base_instructions.md` minus its attribution
  header: codex's own `codex-rs/models-manager/prompt.md` at tag
  `rust-v0.172.0` (openai/codex, Apache-2.0) — the same text the synthetic
  fallback injects for unknown models.

## Re-check rule

When the codex-acp pin in `crews/spec-ops/toolchains/codex.sh` is bumped:

1. The podman-integration lane test
   (`tests/integration/test_codex_model_catalog.py`) runs `codex debug models`
   against the new image and fails closed if the catalog schema or resolution
   changed.
2. Re-diff the entry against the new tag's `model_info_from_slug` and
   `prompt.md`, and update `codex_base_instructions.md` (with its header) if
   the upstream instructions changed.
