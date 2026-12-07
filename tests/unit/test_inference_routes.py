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
    from transport.launcher import _seed_codex_api_key

    podman = Mock()
    _seed_codex_api_key(podman, "crew", "test-key", InferenceRoute("https://gateway.example/v1", "qwen4"))
    calls = podman.container_exec_stdin.call_args_list
    assert len(calls) == 2
    assert b'base_url = "https://gateway.example/v1"' in calls[0].args[2]
    assert b'supports_websockets = false' in calls[0].args[2]
    assert b'model = "qwen4"' in calls[0].args[2]
    assert b'test-key' not in calls[0].args[2]
    podman.container_exec_stdin.assert_called_with(
        "crew", ["codex", "login", "--with-api-key"], b"test-key\n",
    )


def test_codex_login_does_not_expose_subprocess_output():
    from transport.launcher import _seed_codex_api_key

    podman = Mock()
    podman.container_exec_stdin.side_effect = RuntimeError("sensitive output")
    with pytest.raises(RuntimeError, match="^Could not configure the Codex inference provider and API-key authentication\\.$"):
        _seed_codex_api_key(podman, "crew", "test-key", InferenceRoute("https://gateway.example/v1", "qwen4"))


def test_codex_wake_preserves_unrelated_config_and_rejects_route_drift(tmp_path):
    import os
    import subprocess
    import sys

    from transport.launcher import _seed_codex_api_key

    podman = Mock()
    route = InferenceRoute("https://gateway.example/v1", "qwen4")
    _seed_codex_api_key(podman, "crew", "test-key", route)
    command, generated = podman.container_exec_stdin.call_args_list[0].args[1:]
    path = tmp_path / "config.toml"
    config = generated + b'\n[mcp_servers.example]\ncommand = "example-tool"\n'
    path.write_bytes(config)
    env = {**os.environ, "CODEX_HOME": str(tmp_path)}
    script = [sys.executable, *command[1:]]
    assert subprocess.run(script, input=generated, env=env).returncode == 0
    assert path.read_bytes() == config

    path.write_bytes(config.replace(b"https://gateway.example", b"https://other.example"))
    assert subprocess.run(script, input=generated, env=env).returncode != 0
