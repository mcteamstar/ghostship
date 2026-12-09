"""Unit tests for per-crew backend selection on launch (TRN-259).

Drives ``tools.launch`` with a fake Podman client, a temp credential store and
stubbed setup/login collaborators, under a transport whose default backend is
``claude`` (so every ``backend="kiro"`` case proves the argument wins).

Covers:
- backend omitted → transport default; explicit backend overrides it
- disabled / unknown backend → backend_not_enabled, nothing created
- kiro is always launchable even when not listed in GA_CREW_AGENT
- auth gating, login flow and env injection follow the crew's backend
- the resolved backend reaches finish_setup (which records acp_backend)
"""

from __future__ import annotations

import tempfile
import unittest
from unittest.mock import patch

from tests.fakes import FakePodmanClient
from transport.config import Config
from transport.credentials import CredentialStore

from tests.unit.test_lifecycle import _patch_registry_backing


class _EnvRecordingPodman(FakePodmanClient):
    """FakePodmanClient that also keeps the env passed to container_create."""

    def __init__(self):
        super().__init__()
        self.created_envs: list[dict] = []

    def container_create(self, name, image, env, *args, **kwargs):
        self.created_envs.append(dict(env))
        return super().container_create(name, image, env, *args, **kwargs)


class _LaunchHarness(unittest.TestCase):
    ENABLED = "claude"  # GA_CREW_AGENT: kiro is implicitly enabled too

    def setUp(self):
        import transport.login as login_mod
        import transport.registry as reg_mod
        import transport.tools as tools

        self.tools = tools
        self.podman = _EnvRecordingPodman()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = CredentialStore(self._tmp.name)
        self.crews = _patch_registry_backing(self, reg_mod, {})
        self.finish_calls: list[dict] = []
        self.login_calls: list[str] = []

        def fake_finish(podman, crew_id, *args, **kwargs):
            self.finish_calls.append(kwargs)
            return {"crew_id": crew_id, "status": "running", "acp_backend": kwargs["backend"]}

        def fake_login(name):
            def _start(podman, *a, **kw):
                self.login_calls.append(name)
                return {"login_url": f"https://login/{name}", "code": "CODE"}
            return _start

        patchers = [
            patch.object(tools, "GA_CREW_ACP_BACKEND", "claude"),
            patch.object(login_mod, "cfg", Config(ga_crew_agent=self.ENABLED)),
            patch.object(tools, "_get_podman", return_value=self.podman),
            patch.object(tools, "_cred_store", self.store),
            patch.object(tools, "_finish_crew_setup", side_effect=fake_finish),
            patch.object(tools, "_wait_gateway", return_value=True),
            patch.object(tools, "_write_crew_secret"),
            patch.object(tools, "_initiate_login", side_effect=fake_login("kiro")),
            patch.object(tools, "_initiate_claude_login", side_effect=fake_login("claude")),
            patch.object(tools, "_initiate_codex_login", side_effect=fake_login("codex")),
        ]
        for p in patchers:
            p.start()
            self.addCleanup(p.stop)

    def launch(self, **kwargs):
        return self.tools.launch("crew-a", dashboard=False, **kwargs)

    def created_env(self) -> dict:
        env, = self.podman.created_envs
        return env


class TestLaunchCorsPublicOrigin(_LaunchHarness):
    """launch passes the public transport origin into the crew container."""

    def setUp(self):
        super().setUp()
        self.store.put("claude", "setup-token", "claude-token")

    def test_external_public_url_path_is_removed_from_cors_origin(self):
        config = Config(
            ga_host_url="https://academy.example.test:8443/portal/transport/",
            ga_portal_host="192.0.2.88",
            port=65111,
        )

        with patch.object(self.tools, "cfg", config):
            result = self.launch()

        self.assertNotIn("error", result)
        self.assertEqual(
            self.created_env()["KIROCREW_CORS_ORIGINS"],
            "http://gs-crew-a:5476,https://academy.example.test:8443",
        )

    def test_portal_host_fallback_includes_non_default_port(self):
        config = Config(ga_portal_host="portal.example.test", port=65123)

        with patch.object(self.tools, "cfg", config):
            result = self.launch()

        self.assertNotIn("error", result)
        self.assertEqual(
            self.created_env()["KIROCREW_CORS_ORIGINS"],
            "http://gs-crew-a:5476,http://portal.example.test:65123",
        )


class TestBackendSelection(_LaunchHarness):

    def setUp(self):
        super().setUp()
        self.store.put("kiro", "api-key", "kiro-key")
        self.store.put("claude", "setup-token", "claude-token")

    def test_omitted_uses_default(self):
        result = self.launch()
        self.assertNotIn("error", result)
        self.assertEqual(result["acp_profile"], "default")
        self.assertEqual(self.finish_calls[-1]["backend"], "claude")

    def test_explicit_overrides_default(self):
        result = self.launch(backend="kiro")
        self.assertNotIn("error", result)
        self.assertEqual(self.finish_calls[-1]["backend"], "kiro")
        self.assertEqual(result["acp_backend"], "kiro")

    def test_case_insensitive(self):
        self.launch(backend="KIRO")
        self.assertEqual(self.finish_calls[-1]["backend"], "kiro")

    def test_blank_uses_default(self):
        self.launch(backend="  ")
        self.assertEqual(self.finish_calls[-1]["backend"], "claude")

    def test_kiro_always_enabled(self):
        # GA_CREW_AGENT is "claude" only; kiro is still launchable.
        self.assertNotIn("error", self.launch(backend="kiro"))


class TestBackendRejected(_LaunchHarness):

    def _assert_rejected(self, backend):
        result = self.launch(backend=backend)
        self.assertEqual(result["error"], "backend_not_enabled")
        self.assertEqual(result["backend"], backend)
        self.assertEqual(result["enabled"], ["claude", "kiro"])
        self.assertFalse(self.podman.was_called("container_create"))
        self.assertFalse(self.podman.was_called("volume_create"))
        self.assertEqual(self.crews, {})
        self.assertEqual(self.login_calls, [])

    def test_disabled_backend(self):
        self._assert_rejected("codex")
        result = self.launch(backend="codex")
        self.assertIn("backends.codex section in ghostship.yaml", result["instructions"])

    def test_unknown_backend(self):
        self._assert_rejected("gemini")
        result = self.launch(backend="gemini")
        self.assertIn("not a known backend", result["instructions"])
        self.assertNotIn("backends.default", result["instructions"])


class TestAuthFollowsBackend(_LaunchHarness):

    def test_missing_kiro_credential_starts_kiro_flow(self):
        self.store.put("claude", "setup-token", "claude-token")
        result = self.launch(backend="kiro")
        self.assertEqual(result["error"], "not_authenticated")
        self.assertEqual(result["login_url"], "https://login/kiro")
        self.assertEqual(self.login_calls, ["kiro"])
        self.assertFalse(self.podman.was_called("container_create"))

    def test_only_crew_credential_delivered(self):
        self.store.put("kiro", "api-key", "kiro-key")
        self.store.put("claude", "setup-token", "claude-token")
        self.launch(backend="kiro")
        env = self.created_env()
        self.assertEqual(env["KIRO_API_KEY"], "kiro-key")
        self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", env)
        self.assertNotIn("ANTHROPIC_API_KEY", env)

    def test_default_claude_crew_gets_claude_credential_only(self):
        self.store.put("kiro", "api-key", "kiro-key")
        self.store.put("claude", "setup-token", "claude-token")
        self.launch()
        env = self.created_env()
        self.assertEqual(env["CLAUDE_CODE_OAUTH_TOKEN"], "claude-token")
        self.assertNotIn("KIRO_API_KEY", env)


class TestCodexExecutionMode(_LaunchHarness):
    """Codex's own bwrap sandbox is disabled; the Podman crew is the boundary."""

    ENABLED = "claude,codex"

    def setUp(self):
        super().setUp()
        self.store.put("codex", "api-key", "codex-key")

    def test_codex_uses_full_access_mode_inside_the_crew(self):
        result = self.launch(backend="codex")

        self.assertNotIn("error", result)
        self.assertEqual(self.created_env()["INITIAL_AGENT_MODE"], "agent-full-access")
        self.assertEqual(self.created_env()["OPENAI_API_KEY"], "codex-key")
        self.assertEqual(self.finish_calls[-1]["backend"], "codex")

    def test_other_backends_do_not_receive_codex_mode(self):
        self.store.put("claude", "setup-token", "claude-token")

        self.launch(backend="claude")

        self.assertNotIn("INITIAL_AGENT_MODE", self.created_env())


class TestLaunchPollCommit(_LaunchHarness):
    """The launch-time kiro poll commits only while its login flow is still pending (TRN-258)."""

    def setUp(self):
        super().setUp()
        import time
        import transport.login as login_mod
        self.flow = login_mod.KIRO_FLOW
        self.flow._pending = {"container": "ga-login-poll", "state": "started", "started_at": time.time()}
        self.addCleanup(setattr, self.flow, "_pending", None)

    def test_logout_during_poll_stops_launch_without_storing(self):
        def poll_then_logout(podman, container):
            # Logout's abort lands between the poll and the commit.
            self.flow.abort(podman)
            return "kiro-auth-rows"

        with patch.object(self.tools, "_read_auth_from_crew", side_effect=poll_then_logout):
            result = self.launch(backend="kiro")
        self.assertEqual(result["error"], "not_authenticated")
        self.assertIn("cancelled by logout", result["instructions"])
        self.assertIsNone(self.store.get("kiro"))
        self.assertEqual(self.login_calls, [])
        self.assertFalse(self.podman.was_called("container_create"))
        self.assertIsNone(self.flow.state)

    def test_current_poll_stores_credential_and_launches(self):
        with patch.object(self.tools, "_read_auth_from_crew", return_value="kiro-auth-rows"):
            result = self.launch(backend="kiro")
        self.assertNotIn("error", result)
        self.assertEqual(self.store.get("kiro")["method"], "builder-id")
        self.assertIsNone(self.flow.state)


if __name__ == "__main__":
    unittest.main()


class TestCrewsReportsBackend(_LaunchHarness):
    """crews() surfaces each crew's recorded acp_backend side by side."""

    def test_mixed_backends_listed(self):
        self.crews.update({
            "kiro-crew": {"container": "gs-crew-kiro", "status": "stopped", "acp_backend": "kiro"},
            "claude-crew": {"container": "gs-crew-claude", "status": "stopped", "acp_backend": "claude"},
        })
        with patch.object(self.tools, "_get_host_memory_gb_cached", return_value=None):
            listed = {c["crew_id"]: c["acp_backend"] for c in self.tools.crews()["crews"]}
        self.assertEqual(listed, {"kiro-crew": "kiro", "claude-crew": "claude"})


# ── Task 3.6: profile-aware launch tests ──────────────────────────────────────


class TestProfileLaunch(_LaunchHarness):
    """launch() with profile support (TRN-252 task 3.6)."""

    def test_explicit_profile_selects_credential(self):
        """Explicit profile="corp" uses kiro/corp credential, not kiro/default."""
        self.store.put("kiro", "api-key", "kiro-corp-key", profile="corp")
        result = self.launch(backend="kiro", profile="corp")
        self.assertNotIn("error", result)
        self.assertEqual(result["acp_profile"], "corp")
        # finish_setup received acp_profile="corp"
        self.assertEqual(self.finish_calls[-1]["acp_profile"], "corp")

    def test_implicit_single_profile(self):
        """When only kiro/corp exists (no default), profile is resolved implicitly."""
        self.store.put("kiro", "api-key", "kiro-corp-key", profile="corp")
        result = self.launch(backend="kiro")  # no profile arg
        self.assertNotIn("error", result)
        self.assertEqual(result["acp_profile"], "corp")
        self.assertEqual(self.finish_calls[-1]["acp_profile"], "corp")

    def test_missing_named_profile_triggers_auth(self):
        """Explicit profile="corp" with only kiro/default triggers not_authenticated."""
        self.store.put("kiro", "api-key", "kiro-default-key")
        result = self.launch(backend="kiro", profile="corp")
        self.assertEqual(result["error"], "not_authenticated")
        self.assertFalse(self.podman.was_called("container_create"))

    def test_acp_profile_in_registry(self):
        """After a successful launch, the registry entry has the correct acp_profile."""
        self.store.put("kiro", "api-key", "kiro-key")
        result = self.launch(backend="kiro", profile=None)  # default
        self.assertNotIn("error", result)
        self.assertEqual(result["acp_profile"], "default")
        # finish_setup was called with acp_profile="default"
        self.assertEqual(self.finish_calls[-1]["acp_profile"], "default")

    def test_crews_output_includes_acp_profile(self):
        """crews() output includes acp_profile for each crew entry."""
        self.crews.update({
            "default-crew": {
                "container": "gs-crew-def", "status": "stopped",
                "acp_backend": "kiro", "acp_profile": "default",
            },
            "corp-crew": {
                "container": "gs-crew-corp", "status": "stopped",
                "acp_backend": "kiro", "acp_profile": "corp",
            },
            "legacy-crew": {
                "container": "gs-crew-leg", "status": "stopped",
                "acp_backend": "kiro",  # no acp_profile — legacy entry
            },
        })
        with patch.object(self.tools, "_get_host_memory_gb_cached", return_value=None):
            listed = {c["crew_id"]: c.get("acp_profile")
                      for c in self.tools.crews()["crews"]}
        self.assertEqual(listed["default-crew"], "default")
        self.assertEqual(listed["corp-crew"], "corp")
        self.assertEqual(listed["legacy-crew"], "default")  # legacy entry defaults to "default"


class TestLaunchInferenceProfiles(_LaunchHarness):
    ENABLED = "claude,codex"

    def test_backend_profiles_use_their_own_route_and_key(self):
        local = {"base_url": "http://supply.example", "model": {"default": "qwen4"}}
        hosted = {"base_url": None}
        config = Config(
            ga_claude_profiles={"local": local, "default": hosted},
            ga_codex_profiles={"local": local, "default": hosted},
        )
        with patch.object(self.tools, "cfg", config):
            for backend, env_prefix in (("claude", "ANTHROPIC"), ("codex", "OPENAI")):
                self.store.put(backend, "api-key", f"{backend}-local", profile="local")
                self.store.put(backend, "api-key", f"{backend}-hosted")
                for profile, suffix in (("local", "local"), (None, "hosted")):
                    with self.subTest(backend=backend, profile=profile):
                        result = self.tools.launch(
                            f"{backend}-{suffix}", backend=backend,
                            profile=profile, dashboard=False,
                        )
                        self.assertNotIn("error", result)
                        env = self.podman.created_envs[-1]
                        self.assertEqual(env[f"{env_prefix}_API_KEY"], f"{backend}-{suffix}")
                        route = self.finish_calls[-1]["inference_route"]
                        if profile:
                            self.assertEqual(env[f"{env_prefix}_BASE_URL"], "http://supply.example")
                            self.assertEqual(route.model_default, "qwen4")
                        else:
                            self.assertNotIn(f"{env_prefix}_BASE_URL", env)
                            self.assertIsNone(route.model_default)


    def test_credential_stored_base_url_recorded_in_inference_route(self):
        """Credential-stored base_url must appear in the recorded inference_route.

        Regression: TRN-415 added credential.base_url to resolve_route but the
        launch call site in tools.py forgot to pass credential=, so the route
        was recorded with base_url="" and dispatch was blocked by check_route.
        """
        config = Config(
            ga_codex_profiles={"supply": {"model": {"default": "qwen4"}}},
        )
        with patch.object(self.tools, "cfg", config):
            self.store.put("codex", "api-key", "sk-test", profile="supply",
                           base_url="http://supply.example/v1")
            result = self.tools.launch(
                "codex-cred-url", backend="codex", profile="supply", dashboard=False,
            )
            self.assertNotIn("error", result, result)
            route = self.finish_calls[-1]["inference_route"]
            self.assertEqual(route.base_url, "http://supply.example/v1",
                             "Credential base_url must be recorded in inference_route at launch")
            env = self.podman.created_envs[-1]
            self.assertEqual(env["OPENAI_BASE_URL"], "http://supply.example/v1")


class TestLaunchHostCapabilities(_LaunchHarness):
    def test_unavailable_controllers_abort_and_roll_back(self):
        from unittest.mock import Mock

        self.store.put("claude", "setup-token", "fixture-credential")
        self.podman.system_info = Mock(return_value={
            "host": {"cgroupVersion": "v2", "cgroupControllers": ["cpu", "memory"]},
            "store": {"graphRootAllocated": 10, "graphRootUsed": 4},
        })
        with patch.object(self.tools, "cfg", Config(ga_crew_pids=32)):
            result = self.launch(backend="claude")
        self.assertIn("unavailable pids", result["error"])
        self.assertEqual(result["podman_disk_available_bytes"], 6)
        self.assertEqual(self.podman.created_envs, [])
        self.assertNotIn("crew-a", self.crews)
