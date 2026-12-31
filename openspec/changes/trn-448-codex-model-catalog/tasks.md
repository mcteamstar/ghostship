# Tasks

## 1. Curated catalog asset

- [x] 1.1 Vendor the codex base instructions: copy `codex-rs/models-manager/prompt.md` from `openai/codex` tag `rust-v0.172.0` into `transport/data/codex_base_instructions.md` with an attribution header (openai/codex, Apache-2.0, source tag)
- [x] 1.2 Create `transport/data/codex_model_catalog.json`: a `ModelsResponse` with one `qwen4` entry mirroring codex 0.172.0's synthetic fallback field-for-field (`model_info_from_slug` in `codex-rs/models-manager/src/model_info.rs` at the pinned tag), changing only `display_name` ("Qwen4 35B A3B"), `description`, `context_window` and `max_context_window` (519920), and `base_instructions` sourced from 1.1
- [x] 1.3 Add `transport/data/README.md` recording provenance of every number in the catalog (M5 `--ctx-size 524288` from adjutant `mac/m5/swap/config.yaml`, LiteLLM `max_input_tokens: 519920` / `max_output_tokens: 4096` from adjutant `mac/m1/router/config.yaml`) and the re-check rule for codex-acp pin bumps

## 2. Transport injection

- [x] 2.1 Load the curated catalog asset at transport startup (slug → catalog entry map; tolerate a missing/empty asset by disabling injection rather than failing startup)
- [x] 2.2 In `_seed_codex_api_key` (`transport/launcher.py`), when `route.model_default` matches a curated slug: write the catalog JSON to `$CODEX_HOME/ghostship-model-catalog.json` (only when absent) and add `model_catalog_json` to the managed config text; when it does not match, leave the config and file system exactly as today
- [x] 2.3 Extend the inline `write_config` script: merge-add a missing `model_catalog_json` key by rewriting `config.toml` with all existing keys preserved; refuse with the existing managed-configuration error when the key is present with a different value or when an existing catalog file's content differs from the asset

## 3. Tests

- [x] 3.1 Unit: curated-slug crew receives the catalog file and the `model_catalog_json` key; uncurated-slug crew config is byte-identical to pre-change output; kiro/claude crews untouched (fake podman, following existing `tests/unit` launcher coverage)
- [x] 3.2 Unit: migration path — existing `config.toml` without the key gets a merge-add rewrite preserving other keys; conflict paths — differing key value and differing catalog file content both refuse
- [x] 3.3 Unit: catalog asset parses as `ModelsResponse` shape (required keys, single entry, 519920 windows) so a bad edit fails in CI without the image lane
- [x] 3.4 Podman-integration lane: in the built `localhost/spec-ops:latest` image, run `codex debug models` with the shipped asset installed as the managed config and assert `qwen4` resolves with context window 519920 (productized PoC; fails closed when the codex-acp pin changes the catalog schema)

## 4. Docs and ticket

- [x] 4.1 Add a short `docs/troubleshooting.md` entry: codex crews on custom model slugs receive the ghostship model catalog at launch; the "Model metadata ... not found" warning indicates a slug without a curated entry or a stale crew that has not restarted since the catalog shipped
- [x] 4.2 Update TRN-448 with the resolution summary (mechanism chosen, PoC evidence, where the fix lands) once implementation is verified

## 5. Verification

- [x] 5.1 Full unit suite passes (`scripts/run.sh --unit`)
- [x] 5.2 Deploy the transport to corsair, launch a codex:supply crew, dispatch a task, and confirm the task output no longer carries the metadata warning and the crew's `config.toml` + catalog file are as expected
- [x] 5.3 Run the codex e2e suite against corsair (`GHOSTSHIP_E2E_BACKEND=codex:supply bash scripts/run.sh --e2e`) and confirm it stays green

## Workflow follow-up

- Carrier rollout (image rebuild + restart of codex crews) requires explicit operator approval; not part of this change's verification
- `/assimilate` syncs the delta spec into `openspec/specs/crew-lifecycle/backend/spec.md` and archives the change
