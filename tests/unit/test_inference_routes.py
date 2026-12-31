from unittest.mock import Mock

import pytest

from transport.config import Config
from transport.inference_routes import InferenceRoute, check_route, resolve_route
from transport.login import ClaudeLoginFlow, CodexLoginFlow


@pytest.mark.parametrize(
    "backend,method,url_key,flow_type",
    [
        ("claude", "oauth", "ANTHROPIC_BASE_URL", ClaudeLoginFlow),
        ("codex", "chatgpt", "OPENAI_BASE_URL", CodexLoginFlow),
    ],
)
def test_profile_routes(monkeypatch, backend, method, url_key, flow_type):
    monkeypatch.setenv(url_key, "https://legacy.example")
    monkeypatch.setenv(
        f"GA_{backend.upper()}_PROFILES",
        '{"local":{"base_url":"http://supply.example","model":{"default":"qwen4"}},'
        '"native":{"base_url":null}}',
    )
    config = Config.from_env()
    route = resolve_route(config, backend, "local", "api-key")
    assert route.base_url == "http://supply.example"
    assert route.model_default == "qwen4"
    assert resolve_route(config, backend, "native", "api-key").base_url == ""
    assert resolve_route(config, backend, "native", method).base_url == ""
    assert resolve_route(config, backend, "unconfigured", "api-key").base_url == "https://legacy.example"
    assert resolve_route(config, backend, "unconfigured", method).base_url == ""

    monkeypatch.setattr("transport.login.cfg", config)
    podman = Mock()
    result = flow_type().initiate(podman, profile="local")
    assert "requires API-key login" in result["error"]
    assert not podman.mock_calls


@pytest.mark.parametrize("backend", ["claude", "codex"])
def test_route_drift_requires_recreation(monkeypatch, backend):
    env_key = f"GA_{backend.upper()}_PROFILES"
    monkeypatch.setenv(env_key, '{"local":{"base_url":"http://first.example"}}')
    original = resolve_route(Config.from_env(), backend, "local", "api-key")
    crew = {"acp_backend": backend, "acp_profile": "local", "inference_route": original.record()}
    assert check_route(Config.from_env(), None, crew, "api-key") == original

    monkeypatch.setenv(env_key, '{"local":{"base_url":"http://second.example"}}')
    with pytest.raises(ValueError, match=r"Restore the launch-time route.*workspace with evac.*recreate the crew"):
        check_route(Config.from_env(), None, crew, "api-key")


def test_legacy_container_uses_actual_endpoint_for_comparison():
    config = Config(ga_codex_profiles={"hosted": {"base_url": None}})
    podman = Mock()
    crew = {"acp_backend": "codex", "acp_profile": "hosted", "container": "old"}
    podman.container_inspect.return_value = {"Config": {"Env": []}}
    assert check_route(config, podman, crew, "chatgpt").base_url == ""
    podman.container_inspect.return_value = {
        "Config": {"Env": ["OPENAI_BASE_URL=http://legacy.example"]}
    }
    with pytest.raises(ValueError, match=r"Restore the launch-time route.*workspace with evac.*recreate the crew"):
        check_route(config, podman, crew, "chatgpt")


def test_codex_login_seeds_key_through_stdin():
    import json

    from transport.launcher import _seed_codex_api_key

    podman = Mock()
    _seed_codex_api_key(podman, "crew", "test-key", InferenceRoute("https://gateway.example/v1", "qwen4"))
    calls = podman.container_exec_stdin.call_args_list
    assert len(calls) == 2
    payload = json.loads(calls[0].args[2])
    config = payload["config"]
    assert 'base_url = "https://gateway.example/v1"' in config
    assert 'supports_websockets = false' in config
    assert 'model = "qwen4"' in config
    # qwen4 is a curated slug: the payload carries the catalog document and
    # the managed config points at it by bare filename (resolved against CODEX_HOME)
    assert 'model_catalog_json = "ghostship-model-catalog.json"' in config
    assert payload["catalog_name"] == "ghostship-model-catalog.json"
    assert payload["catalog"] is not None
    assert '"slug": "qwen4"' in payload["catalog"]
    assert b'test-key' not in calls[0].args[2]
    podman.container_exec_stdin.assert_called_with(
        "crew", ["codex", "login", "--with-api-key"], b"test-key\n",
    )


def test_codex_seed_skips_catalog_for_uncurated_slug():
    import json

    from transport.launcher import _seed_codex_api_key

    podman = Mock()
    _seed_codex_api_key(podman, "crew", "test-key", InferenceRoute("https://gateway.example/v1", "not-a-curated-slug"))
    calls = podman.container_exec_stdin.call_args_list
    assert len(calls) == 2
    payload = json.loads(calls[0].args[2])
    assert payload["catalog"] is None
    assert "model_catalog_json" not in payload["config"]


def test_codex_login_does_not_expose_subprocess_output():
    from transport.launcher import _seed_codex_api_key

    podman = Mock()
    podman.container_exec_stdin.side_effect = RuntimeError("sensitive output")
    with pytest.raises(RuntimeError, match="^Could not configure the Codex inference provider and API-key authentication\\.$"):
        _seed_codex_api_key(podman, "crew", "test-key", InferenceRoute("https://gateway.example/v1", "qwen4"))


def test_codex_wake_preserves_unrelated_config_and_rejects_route_drift(tmp_path):
    import json
    import os
    import subprocess
    import sys

    from transport.launcher import _seed_codex_api_key

    podman = Mock()
    route = InferenceRoute("https://gateway.example/v1", "qwen4")
    _seed_codex_api_key(podman, "crew", "test-key", route)
    command, generated = podman.container_exec_stdin.call_args_list[0].args[1:]
    envelope = json.loads(generated)
    path = tmp_path / "config.toml"
    # A crew config from before the catalog shipped: no model_catalog_json key,
    # plus an unrelated section the migration must preserve byte-for-byte.
    config = envelope["config"] + '\n[mcp_servers.example]\ncommand = "example-tool"\n'
    path.write_text(config)
    env = {**os.environ, "CODEX_HOME": str(tmp_path)}
    script = [sys.executable, *command[1:]]
    result = subprocess.run(script, input=generated, env=env, capture_output=True)
    assert result.returncode == 0, result.stderr
    migrated = path.read_text()
    assert '[mcp_servers.example]' in migrated
    assert 'command = "example-tool"' in migrated
    assert 'model_catalog_json = "ghostship-model-catalog.json"' in migrated
    # The merge-add is idempotent: a second pass changes nothing.
    subprocess.run(script, input=generated, env=env, capture_output=True, check=True)
    assert path.read_text() == migrated

    path.write_text(migrated.replace("https://gateway.example", "https://other.example"))
    assert subprocess.run(script, input=generated, env=env, capture_output=True).returncode != 0


# ── TRN-415: credential-stored URL ───────────────────────────────────────────

@pytest.mark.parametrize("backend", ["claude", "codex"])
def test_credential_url_wins_over_config(monkeypatch, backend):
    """Credential base_url takes precedence over config profile URL."""
    env_key = f"GA_{backend.upper()}_PROFILES"
    monkeypatch.setenv(env_key, '{"supply":{"base_url":"http://config.example/v1"}}')
    config = Config.from_env()
    credential = {"base_url": "http://cred.example/v1"}
    route = resolve_route(config, backend, "supply", "api-key", credential=credential)
    assert route.base_url == "http://cred.example/v1"


@pytest.mark.parametrize("backend", ["claude", "codex"])
def test_config_url_used_when_credential_has_no_url(monkeypatch, backend):
    """Config profile URL used when credential carries no base_url."""
    env_key = f"GA_{backend.upper()}_PROFILES"
    monkeypatch.setenv(env_key, '{"supply":{"base_url":"http://config.example/v1"}}')
    config = Config.from_env()
    route = resolve_route(config, backend, "supply", "api-key", credential={})
    assert route.base_url == "http://config.example/v1"


@pytest.mark.parametrize("backend", ["claude", "codex"])
def test_backend_default_when_neither_has_url(monkeypatch, backend):
    """Backend default URL used when neither credential nor config supplies one."""
    url_key = "ANTHROPIC_BASE_URL" if backend == "claude" else "OPENAI_BASE_URL"
    monkeypatch.setenv(url_key, "https://default.example")
    monkeypatch.delenv(f"GA_{backend.upper()}_PROFILES", raising=False)
    config = Config.from_env()
    route = resolve_route(config, backend, "default", "api-key", credential={})
    assert route.base_url == "https://default.example"


@pytest.mark.parametrize("backend", ["claude", "codex"])
def test_check_route_immutability_fires_when_credential_url_changes(monkeypatch, backend):
    """Drift in credential-stored URL triggers the recreate-required error."""
    env_key = f"GA_{backend.upper()}_PROFILES"
    monkeypatch.setenv(env_key, '{}')
    config = Config.from_env()
    cred_v1 = {"base_url": "http://v1.example/v1", "method": "api-key"}
    original = resolve_route(config, backend, "supply", "api-key", credential=cred_v1)
    crew = {"acp_backend": backend, "acp_profile": "supply",
            "inference_route": original.record()}
    assert check_route(config, None, crew, "api-key", credential=cred_v1) == original

    cred_v2 = {"base_url": "http://v2.example/v1", "method": "api-key"}
    with pytest.raises(ValueError, match=r"Restore the launch-time route"):
        check_route(config, None, crew, "api-key", credential=cred_v2)


@pytest.mark.parametrize("backend", ["claude", "codex"])
def test_credential_url_none_falls_through_to_config(monkeypatch, backend):
    """Explicit None base_url in credential falls through to config."""
    env_key = f"GA_{backend.upper()}_PROFILES"
    monkeypatch.setenv(env_key, '{"supply":{"base_url":"http://config.example/v1"}}')
    config = Config.from_env()
    route = resolve_route(config, backend, "supply", "api-key",
                          credential={"base_url": None})
    assert route.base_url == "http://config.example/v1"
