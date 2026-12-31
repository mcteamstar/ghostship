"""TRN-448: curated codex model catalog — loader, injection gating, drift rules."""

import json
import os
import pathlib
import subprocess
import sys
import tomllib
from unittest.mock import Mock

import pytest

from transport.inference_routes import InferenceRoute

import transport.launcher as launcher


ROUTE_URL = "https://gateway.example/v1"


def _seed_payload(slug):
    """Run _seed_codex_api_key against a Mock podman; return (command, stdin bytes)."""
    podman = Mock()
    launcher._seed_codex_api_key(
        podman, "crew", "test-key", InferenceRoute(ROUTE_URL, slug)
    )
    calls = podman.container_exec_stdin.call_args_list
    assert len(calls) == 2
    command, generated = calls[0].args[1:]
    return command, generated


def _run_script(command, generated, codex_home):
    env = {**os.environ, "CODEX_HOME": str(codex_home)}
    script = [sys.executable, *command[1:]]
    return subprocess.run(script, input=generated, env=env, capture_output=True)


# ── Loader (task 2.1: tolerate missing/empty assets) ─────────────────────────

@pytest.fixture
def load_catalog(monkeypatch):
    monkeypatch.setattr(launcher, "_codex_catalog_cache", None)

    def load(asset):
        monkeypatch.setattr(launcher, "_CODEX_CATALOG_ASSET", pathlib.Path(asset))
        return launcher._codex_model_catalog()

    return load


def test_loader_missing_asset_disables_injection(tmp_path, load_catalog):
    result = load_catalog(tmp_path / "nope.json")
    assert result == {"text": None, "slugs": set()}


def test_loader_malformed_asset_disables_injection(tmp_path, load_catalog):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert load_catalog(bad) == {"text": None, "slugs": set()}
    assert load_catalog(bad) == {"text": None, "slugs": set()}


def test_loader_empty_models_disables_injection(tmp_path, load_catalog):
    empty = tmp_path / "empty.json"
    empty.write_text(json.dumps({"models": []}))
    assert load_catalog(empty) == {"text": None, "slugs": set()}


def test_loader_reads_shipped_asset(monkeypatch):
    monkeypatch.setattr(launcher, "_codex_catalog_cache", None)
    result = launcher._codex_model_catalog()
    assert result["slugs"] == {"qwen4"}
    doc = json.loads(result["text"])
    assert [m["slug"] for m in doc["models"]] == ["qwen4"]


# ── Asset shape (task 3.3: fails in CI without the image lane) ───────────────

def test_shipped_asset_shape():
    doc = json.loads(launcher._CODEX_CATALOG_ASSET.read_text())
    assert set(doc) == {"models"}
    (entry,) = doc["models"]
    required = {
        "slug", "display_name", "supported_reasoning_levels", "shell_type",
        "visibility", "supported_in_api", "priority", "availability_nux",
        "upgrade", "support_verbosity", "default_verbosity",
        "apply_patch_tool_type", "truncation_policy",
        "experimental_supported_tools",
    }
    assert required <= set(entry), required - set(entry)
    # Mirrors codex 0.172.0's synthetic fallback except the context window.
    assert entry["slug"] == "qwen4"
    assert entry["context_window"] == 519920
    assert entry["max_context_window"] == 519920
    assert entry["truncation_policy"] == {"mode": "bytes", "limit": 10000}
    assert entry["shell_type"] == "unified_exec"
    # Must deviate from the fallback's "none": codex-acp's newSession refuses
    # an empty listModels result, and codex only lists picker-visible entries.
    assert entry["visibility"] == "list"
    assert entry["input_modalities"] == ["text", "image"]
    assert entry["base_instructions"].startswith("You are a coding agent")


def test_base_instructions_asset_stays_in_sync():
    instructions = (
        pathlib.Path(launcher.__file__).resolve().parent
        / "data" / "codex_base_instructions.md"
    ).read_text()
    body = instructions.split("-->", 1)[1].lstrip("\n")
    doc = json.loads(launcher._CODEX_CATALOG_ASSET.read_text())
    assert doc["models"][0]["base_instructions"] == body


# ── Injection gating and write/drift matrix (tasks 3.1, 3.2) ─────────────────

def test_curated_seed_points_config_at_catalog_file():
    command, generated = _seed_payload("qwen4")
    payload = json.loads(generated)
    config = payload["config"]
    assert 'model_catalog_json = "ghostship-model-catalog.json"' in config
    # The key must precede the first table header or TOML scopes it wrongly.
    lines = config.splitlines()
    key_at = next(i for i, l in enumerate(lines) if l.startswith("model_catalog_json"))
    table_at = next(i for i, l in enumerate(lines) if l.startswith("["))
    assert key_at < table_at
    assert payload["catalog"] is not None
    assert payload["catalog_name"] == "ghostship-model-catalog.json"


def test_uncurated_seed_config_has_no_catalog(tmp_path):
    command, generated = _seed_payload("not-a-curated-slug")
    payload = json.loads(generated)
    assert payload["catalog"] is None
    assert "model_catalog_json" not in payload["config"]

    # A crew whose config already exists must come out byte-identical.
    existing = (
        tmp_path / "config.toml"
    )
    existing.write_text(payload["config"])
    before = existing.read_bytes()
    result = _run_script(command, generated, tmp_path)
    assert result.returncode == 0, result.stderr
    assert existing.read_bytes() == before
    assert not (tmp_path / "ghostship-model-catalog.json").exists()


def test_fresh_seed_writes_config_and_catalog(tmp_path):
    command, generated = _seed_payload("qwen4")
    result = _run_script(command, generated, tmp_path)
    assert result.returncode == 0, result.stderr
    config = tomllib.loads((tmp_path / "config.toml").read_text())
    assert config["model_catalog_json"] == "ghostship-model-catalog.json"
    catalog = json.loads((tmp_path / "ghostship-model-catalog.json").read_text())
    assert catalog["models"][0]["slug"] == "qwen4"


def test_conflicting_catalog_key_is_refused(tmp_path):
    command, generated = _seed_payload("qwen4")
    assert _run_script(command, generated, tmp_path).returncode == 0
    (tmp_path / "config.toml").write_text(
        (tmp_path / "config.toml").read_text().replace(
            '"ghostship-model-catalog.json"', '"other-catalog.json"'
        )
    )
    before = (tmp_path / "config.toml").read_bytes()
    result = _run_script(command, generated, tmp_path)
    assert result.returncode != 0
    assert (tmp_path / "config.toml").read_bytes() == before


def test_drifted_catalog_content_is_refused_without_half_updates(tmp_path):
    command, generated = _seed_payload("qwen4")
    assert _run_script(command, generated, tmp_path).returncode == 0
    config_before = (tmp_path / "config.toml").read_bytes()
    (tmp_path / "ghostship-model-catalog.json").write_text('{"models": []}')
    result = _run_script(command, generated, tmp_path)
    assert result.returncode != 0
    # Refusal happens before any write: the config keeps pointing at the
    # (divergent) catalog rather than being rewritten underneath it.
    assert (tmp_path / "config.toml").read_bytes() == config_before


def test_missing_catalog_file_is_restored(tmp_path):
    command, generated = _seed_payload("qwen4")
    assert _run_script(command, generated, tmp_path).returncode == 0
    (tmp_path / "ghostship-model-catalog.json").unlink()
    result = _run_script(command, generated, tmp_path)
    assert result.returncode == 0, result.stderr
    catalog = json.loads((tmp_path / "ghostship-model-catalog.json").read_text())
    assert catalog["models"][0]["slug"] == "qwen4"


def test_merge_add_preserves_tables_and_is_idempotent(tmp_path):
    command, generated = _seed_payload("qwen4")
    payload = json.loads(generated)
    legacy = (
        payload["config"].replace('model_catalog_json = "ghostship-model-catalog.json"\n', "")
        + '\n[mcp_servers.example]\ncommand = "example-tool"\n'
    )
    (tmp_path / "config.toml").write_text(legacy)
    result = _run_script(command, generated, tmp_path)
    assert result.returncode == 0, result.stderr
    merged = (tmp_path / "config.toml").read_text()
    assert '[mcp_servers.example]' in merged
    config = tomllib.loads(merged)
    assert config["model_catalog_json"] == "ghostship-model-catalog.json"
    assert config["mcp_servers"]["example"]["command"] == "example-tool"
    # The inserted key stayed top-level (before the first table).
    lines = merged.splitlines()
    key_at = next(i for i, l in enumerate(lines) if l.startswith("model_catalog_json"))
    table_at = next(i for i, l in enumerate(lines) if l.startswith("["))
    assert key_at < table_at
    again = _run_script(command, generated, tmp_path)
    assert again.returncode == 0, again.stderr
    assert (tmp_path / "config.toml").read_text() == merged
