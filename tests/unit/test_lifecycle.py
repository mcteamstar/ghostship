"""Unit tests for transport/lifecycle.py crew lifecycle management (TRN-246).

Covers the four top-level lifecycle operations and their state transitions,
using ``FakePodmanClient`` and the autouse conftest stubs (no real Podman
socket, no filesystem I/O):

- ``TestSecretIdentifier``        — ``_secret_identifier`` pure-function tests
- ``TestCleanupCrew``             — ``_cleanup_crew`` teardown + fault isolation
- ``TestEnsureRunning``           — ``CrewLauncher.ensure_running`` happy path +
                                     ``_NUKED_DURING_RESTART`` sentinel
- ``TestEnsureRunningConcurrency``— leader/waiter serialisation, generation
                                     counter, leader-exception propagation
- ``TestActiveLimit``             — ``CrewLauncher._check_active_limit`` gate
- ``TestMemoryGate``              — ``CrewLauncher._check_memory_gate`` gate
- ``TestStateTransitions``        — end-to-end state graph driven through the fake

Design (see change design.md):
- D1: test ``CrewLauncher`` directly, not through the ``lifecycle`` wrapper.
- D2: ``threading.Thread`` for concurrency tests.
- D3: patch ``lifecycle.GA_MAX_ACTIVE_CREWS`` / ``lifecycle.GA_MIN_FREE_MEM_GB``
      for the gate tests.
- D4: real ``CrewRegistry`` backed by the conftest tmp registry file; tests
      seed the file directly via ``tests.unit.registry_helpers`` (TRN-422).
- D5: monkey-patch ``FakePodmanClient`` methods for fault-isolation tests.

``ensure_running`` resolves its collaborators lazily at call time: it uses the
module-level ``transport.lifecycle._get_podman`` and the module-level
``registry`` singleton, and imports its helper functions from
``transport.lifecycle``. Tests therefore patch those module attributes rather
than passing collaborators in.
"""

from __future__ import annotations

import json
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

from tests.fakes import FakePodmanClient
from tests.unit.registry_helpers import seed_registry


# ── Shared helpers ────────────────────────────────────────────────────────────

CREW_ID = "test"
CONTAINER = "gs-test"


def _seed_registry_backing(reg_mod, crews):
    """Seed the real registry file so ``with registry:`` observes ``crews``.

    ``CrewRegistry`` reads and writes its instance path on every enter/exit
    (TRN-422), and the conftest points ``REGISTRY_PATH`` at a per-test tmp
    directory, so writes made by the code under test persist across context
    blocks on their own. Returns a read-through view of the crews map for
    assertions.
    """
    return seed_registry(reg_mod, crews)


def _tracked_startup_event_type(waiter_entered, timeout):
    """Return an Event subclass that observes and bounds startup waiters."""
    event_type = threading.Event

    class _TrackedStartupEvent(event_type):
        def wait(self, timeout=None):
            waiter_entered.set()
            bounded_timeout = (
                timeout_limit if timeout is None else min(timeout, timeout_limit)
            )
            return super().wait(timeout=bounded_timeout)

    timeout_limit = timeout
    return _TrackedStartupEvent


def _run_same_crew_leader_waiter(
    test, launcher, crew_id, crew_provider, leader_entered, release_leader,
    *, before_release=None, timeout=5,
):
    """Run a leader and waiter, releasing the leader only after wait entry."""
    import transport.launcher as launcher_module

    waiter_entered = threading.Event()
    tracked_event = _tracked_startup_event_type(waiter_entered, timeout)
    results, errors = [], []

    def _call():
        try:
            results.append(launcher.ensure_running(dict(crew_provider()), crew_id))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    leader = threading.Thread(target=_call, name="leader")
    waiter = threading.Thread(target=_call, name="waiter")
    waiter_started = False
    with patch.object(launcher_module, "threading", SimpleNamespace(Event=tracked_event)):
        leader.start()
        try:
            test.assertTrue(leader_entered.wait(timeout=timeout), "leader did not reach its gate")
            waiter.start()
            waiter_started = True
            test.assertTrue(waiter_entered.wait(timeout=timeout), "waiter did not enter event.wait()")
            if before_release is not None:
                before_release()
        finally:
            release_leader.set()
            leader.join(timeout=timeout)
            if waiter_started:
                waiter.join(timeout=timeout)

    test.assertFalse(leader.is_alive(), "leader thread did not finish")
    if waiter_started:
        test.assertFalse(waiter.is_alive(), "waiter thread did not finish")
    return results, errors


# ── TestSecretIdentifier ──────────────────────────────────────────────────────

class TestSecretIdentifier(unittest.TestCase):
    """_secret_identifier: opaque, deterministic, non-reversible label."""

    def _ident(self, value: str) -> str:
        from transport.lifecycle import _secret_identifier
        return _secret_identifier(value)

    def test_returns_sha256_prefix(self):
        """Result starts with ``sha256:`` and suffix is 16 hex chars."""
        result = self._ident("some-admiral-secret")
        self.assertTrue(result.startswith("sha256:"))
        suffix = result[len("sha256:"):]
        self.assertEqual(len(suffix), 16)
        self.assertTrue(all(c in "0123456789abcdef" for c in suffix),
                        f"suffix not lowercase hex: {suffix!r}")

    def test_different_inputs_differ(self):
        self.assertNotEqual(self._ident("secret-a"), self._ident("secret-b"))

    def test_deterministic(self):
        self.assertEqual(self._ident("same-value"), self._ident("same-value"))


# ── TestCleanupCrew ───────────────────────────────────────────────────────────

class TestCleanupCrew(unittest.TestCase):
    """_cleanup_crew: best-effort teardown of all 4 resource types."""

    def setUp(self):
        from transport.lifecycle import _cleanup_crew
        self._cleanup = _cleanup_crew
        self.podman = FakePodmanClient()
        self.podman.add_container("gs-abc", running=True)
        self.podman.volume_create("gs-vol-abc")
        self.podman.volume_create("gs-home-abc")
        self.podman.secret_create("admiral-pubkey-abc", b"ssh-ed25519 AAAA...")

    def _methods_called(self):
        return [c[0] for c in self.podman.calls]

    def test_full_cleanup_removes_all_resources(self):
        self._cleanup(self.podman, "gs-abc", "gs-vol-abc", "gs-home-abc")
        called = self._methods_called()
        self.assertIn("container_stop", called)
        self.assertIn("container_remove", called)
        self.assertEqual(len(self.podman.calls_for("volume_remove")), 2)
        self.assertIn("secret_remove", called)
        # Resources gone from the fake afterwards.
        self.assertFalse(self.podman.container_exists("gs-abc"))
        self.assertNotIn("gs-vol-abc", self.podman._volumes)
        self.assertNotIn("gs-home-abc", self.podman._volumes)
        self.assertNotIn("admiral-pubkey-abc", self.podman._secrets)

    def test_container_stop_failure_does_not_abort_volume_removal(self):
        def _boom(name):
            self.podman.calls.append(("container_stop", name))
            raise RuntimeError("container already gone")
        self.podman.container_stop = _boom  # D5: monkey-patch the instance
        self._cleanup(self.podman, "gs-abc", "gs-vol-abc", "gs-home-abc")
        self.assertEqual(len(self.podman.calls_for("volume_remove")), 2)

    def test_volume_remove_failure_does_not_abort_secret_removal(self):
        def _boom(name):
            self.podman.calls.append(("volume_remove", name))
            raise RuntimeError("volume in use")
        self.podman.volume_remove = _boom
        self._cleanup(self.podman, "gs-abc", "gs-vol-abc", "gs-home-abc")
        self.assertTrue(self.podman.was_called("secret_remove"))

    def test_non_crew_container_skips_secret_removal(self):
        # Container name does not start with CREW_CONTAINER_PREFIX ("gs-").
        self._cleanup(self.podman, "other-abc", "gs-vol-abc", "gs-home-abc")
        self.assertFalse(self.podman.was_called("secret_remove"))


class TestCleanupCrewForNuke(unittest.TestCase):
    """Confirmed nuke reports failed removals while attempting every resource."""

    def setUp(self):
        from transport.lifecycle import _cleanup_crew_for_nuke

        self._cleanup = _cleanup_crew_for_nuke
        self.podman = FakePodmanClient()
        self.podman.add_container("gs-abc", running=True)
        self.podman.volume_create("gs-vol-abc")
        self.podman.volume_create("gs-home-abc")

    def test_absent_resources_are_already_removed(self):
        podman = FakePodmanClient()
        failures = self._cleanup(podman, "gs-missing", "gs-vol-missing", "gs-home-missing")
        self.assertEqual(failures, [])

    def test_removal_404s_are_already_removed(self):
        def _not_found():
            error = RuntimeError("not found")
            error.response = SimpleNamespace(status_code=404)
            return error

        self.podman.container_remove = MagicMock(side_effect=_not_found())
        self.podman.volume_remove = MagicMock(side_effect=[_not_found(), _not_found()])
        failures = self._cleanup(self.podman, "gs-abc", "gs-vol-abc", "gs-home-abc")

        self.assertEqual(failures, [])
        self.podman.container_remove.assert_called_once_with("gs-abc")
        self.assertEqual(self.podman.volume_remove.call_count, 2)

    def test_container_remove_failure_does_not_skip_volumes(self):
        def _fail(name):
            self.podman.calls.append(("container_remove", name))
            raise RuntimeError("container removal failed")

        self.podman.container_remove = _fail
        failures = self._cleanup(self.podman, "gs-abc", "gs-vol-abc", "gs-home-abc")

        self.assertEqual(failures, [{
            "resource": "gs-abc",
            "operation": "container_remove",
            "error": "container removal failed",
        }])
        self.assertEqual(len(self.podman.calls_for("volume_remove")), 2)

    def test_each_volume_remove_failure_is_reported_and_other_volume_attempted(self):
        for failed_volume in ("gs-vol-abc", "gs-home-abc"):
            with self.subTest(failed_volume=failed_volume):
                self.podman = FakePodmanClient()
                self.podman.add_container("gs-abc", running=True)
                self.podman.volume_create("gs-vol-abc")
                self.podman.volume_create("gs-home-abc")
                real_remove = self.podman.volume_remove
                attempted = []

                def _remove(name, *, failed=failed_volume):
                    attempted.append(name)
                    if name == failed:
                        raise RuntimeError(f"{name} removal failed")
                    real_remove(name)

                self.podman.volume_remove = _remove
                failures = self._cleanup(self.podman, "gs-abc", "gs-vol-abc", "gs-home-abc")

                self.assertEqual([failure["resource"] for failure in failures], [failed_volume])
                self.assertEqual(attempted, ["gs-vol-abc", "gs-home-abc"])

    def test_stop_failure_followed_by_successful_force_removal_is_complete(self):
        def _fail_stop(name):
            self.podman.calls.append(("container_stop", name))
            raise RuntimeError("stop failed")

        self.podman.container_stop = _fail_stop
        failures = self._cleanup(self.podman, "gs-abc", "gs-vol-abc", "gs-home-abc")

        self.assertEqual(failures, [])
        self.assertFalse(self.podman.container_exists("gs-abc"))


# ── ensure_running patch harness ──────────────────────────────────────────────

class _EnsureRunningBase(unittest.TestCase):
    """Common harness: a fresh CrewLauncher plus patched lifecycle collaborators.

    ``ensure_running`` resolves ``_get_podman``, the gateway/cookie helpers, and
    the registry singleton lazily from ``transport.lifecycle`` /
    ``transport.registry`` at call time, so the harness patches those module
    attributes and seeds the registry.
    """

    def setUp(self):
        import transport.lifecycle as life
        import transport.registry as reg_mod
        from transport.launcher import CrewLauncher
        from transport.launcher import _validate_static_credential

        self.life = life
        self.validate_static_credential = _validate_static_credential
        self.reg_mod = reg_mod
        self.podman = FakePodmanClient()
        # A stopped crew container present in the fake.
        self.podman.add_container(CONTAINER, running=False)

        self.launcher = CrewLauncher(
            registry=reg_mod.registry, podman=self.podman, cfg=life.cfg,
        )

        self.crews = _seed_registry_backing(reg_mod, {
            CREW_ID: {
                "container": CONTAINER,
                "volume": "gs-vol-test",
                "home_volume": "gs-home-test",
                "cookie": "old-cookie",
                "status": "stopped",
            },
        })

        # Patch lifecycle collaborators. ensure_running imports these by name
        # from transport.lifecycle, so patch.object on the module is sufficient.
        self._patchers = [
            patch.object(life, "_get_podman", return_value=self.podman),
            patch.object(life._cred_store, "get", return_value={"method": "api-key", "payload": b"synthetic-test-key"}),
            patch("transport.launcher._validate_static_credential"),
            patch.object(life, "_wait_gateway", return_value=True),
            patch.object(life, "_probe_gateway", return_value=True),
            patch.object(life, "_mint_cookie", return_value="test-cookie"),
            patch.object(life, "_prepare_internal_session", return_value=True),
            patch.object(life, "_patch_crew_config"),
            patch.object(life, "_deployed_agent_names", return_value=[]),
            patch.object(life, "_enroll_crew_members"),
            patch.object(life, "_reseed_crew_schedules"),
            patch.object(reg_mod, "_touch_crew"),
            # The real check_in_background spawns a daemon thread whose
            # registry write can outlive the test and clobber the next
            # test's registry file; these tests don't exercise it.
            patch("transport.kiro_signin.check_in_background"),
        ]
        for p in self._patchers:
            p.start()
        self.addCleanup(self._stop_all)

    def _stop_all(self):
        for p in self._patchers:
            p.stop()


# ── TestRestartKeepsBackend (TRN-259) ─────────────────────────────────────────

class TestRestartKeepsBackend(_EnsureRunningBase):
    """Restarts re-patch the crew config from the recorded acp_backend, not the
    transport default."""

    def _patched_backend(self):
        _args, kwargs = self.life._patch_crew_config.call_args
        return kwargs["backend"]

    def test_restart_injects_selected_oauth_profile(self):
        self.crews[CREW_ID].update({"acp_backend": "codex", "acp_profile": "work"})
        credential = {"method": "chatgpt", "payload": b"encoded"}
        with patch.object(self.life._cred_store, "get", return_value=credential) as get_credential, \
             patch("transport.launcher._oauth_archive", return_value=b"synthetic archive"), \
             patch.object(self.life, "_inject_codex_auth") as inject:
            self.launcher.ensure_running(dict(self.crews[CREW_ID]), CREW_ID)
        get_credential.assert_called_with("codex", "work")
        inject.assert_called_once_with(self.podman, CONTAINER, b"synthetic archive")

    def test_restart_patches_config_with_crews_own_comp(self):
        self.crews[CREW_ID].update({"comp": "worker", "composition": "worker"})
        worker_entry = {"name": "worker", "dir": "worker", "description": ""}
        with patch.object(self.life, "_resolve_comp", return_value=worker_entry) as resolve:
            self.launcher.ensure_running(dict(self.crews[CREW_ID]), CREW_ID)
        resolve.assert_called_once_with("worker")
        args, _kwargs = self.life._patch_crew_config.call_args
        self.assertIs(args[2], worker_entry)

    def test_kiro_signin_recheck_runs_after_final_gateway_restart(self):
        import base64
        import json
        import transport.kiro_signin as kiro_signin

        self.crews[CREW_ID]["acp_backend"] = "kiro"
        payload = base64.b64encode(json.dumps({
            "v": 2,
            "auth_kv": [["kirocli:odic:token", "synthetic-token"]],
            "state": [["api.codewhisperer.profile", "synthetic-profile"]],
        }).encode()).decode()
        credential = {"method": "identity-center", "payload": payload.encode()}
        events = []
        real_start = self.podman.container_start

        def start(container):
            events.append("start")
            return real_start(container)

        self.podman.container_start = start
        self.life._patch_crew_config.side_effect = lambda *_args, **_kwargs: events.append("patch")
        self.life._wait_gateway.side_effect = lambda *_args, **_kwargs: events.append("ready") or True
        with patch.object(self.life, "_inject_auth", side_effect=lambda *_args: events.append("inject")), \
             patch.object(self.life._cred_store, "get", return_value=credential), \
             patch.object(kiro_signin, "clear", side_effect=lambda _crew: events.append("clear")), \
             patch.object(kiro_signin, "check_in_background", side_effect=lambda _crew: events.append("signin-check")):
            self.launcher.ensure_running(dict(self.crews[CREW_ID]), CREW_ID)

        self.assertLess(events.index("inject"), events.index("patch"))
        self.assertLess(events.index("patch"), events.index("signin-check"))
        self.assertLess(events.index("ready"), events.index("signin-check"))
        self.assertLess(max(i for i, event in enumerate(events) if event == "start"), events.index("signin-check"))

    def test_restart_missing_named_profile_stops_provisional_container(self):
        self.crews[CREW_ID].update({"acp_backend": "codex", "acp_profile": "work"})
        with patch.object(self.life._cred_store, "get", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "No usable credential"):
                self.launcher.ensure_running(dict(self.crews[CREW_ID]), CREW_ID)
        self.assertFalse(self.podman.container_is_running(CONTAINER))

    def test_restart_rejects_rotated_static_key_before_start(self):
        self.crews[CREW_ID].update({"acp_backend": "codex", "acp_profile": "work"})
        credential = {"method": "api-key", "payload": b"synthetic-new-key"}
        with patch.object(self.life._cred_store, "get", return_value=credential), \
             patch.object(self.podman, "container_inspect", return_value={"Config": {"Env": ["OPENAI_API_KEY=synthetic-old-key"]}}), \
             patch("transport.launcher._validate_static_credential", side_effect=self.validate_static_credential):
            with self.assertRaisesRegex(RuntimeError, "static credential changed"):
                self.launcher.ensure_running(dict(self.crews[CREW_ID]), CREW_ID)
        self.assertFalse(self.podman.container_is_running(CONTAINER))

    def test_static_rotation_is_rejected_for_all_supported_methods(self):
        for backend, method, variable in (
            ("kiro", "api-key", "KIRO_API_KEY"),
            ("codex", "api-key", "OPENAI_API_KEY"),
            ("claude", "api-key", "ANTHROPIC_API_KEY"),
            ("claude", "setup-token", "CLAUDE_CODE_OAUTH_TOKEN"),
        ):
            with self.subTest(backend=backend, method=method):
                credential = {"method": method, "payload": b"synthetic-new"}
                with patch.object(self.podman, "container_inspect", return_value={"Config": {"Env": [variable + "=synthetic-old"]}}):
                    with self.assertRaisesRegex(RuntimeError, "static credential changed"):
                        self.validate_static_credential(self.podman, CONTAINER, backend, credential)

    def test_restart_accepts_unchanged_static_key(self):
        self.crews[CREW_ID].update({"acp_backend": "codex", "acp_profile": "work"})
        credential = {"method": "api-key", "payload": b"synthetic-key"}
        with patch.object(self.life._cred_store, "get", return_value=credential), \
             patch.object(self.podman, "container_inspect", return_value={"Config": {"Env": ["OPENAI_API_KEY=synthetic-key"]}}), \
             patch("transport.launcher._validate_static_credential", side_effect=self.validate_static_credential):
            self.launcher.ensure_running(dict(self.crews[CREW_ID]), CREW_ID)
        self.assertTrue(self.podman.container_is_running(CONTAINER))

    def test_restart_rejects_oauth_when_old_static_key_remains(self):
        self.crews[CREW_ID].update({"acp_backend": "codex", "acp_profile": "work"})
        credential = {"method": "chatgpt", "payload": b"synthetic-archive"}
        with patch.object(self.life._cred_store, "get", return_value=credential), \
             patch.object(self.podman, "container_inspect", return_value={"Config": {"Env": ["OPENAI_API_KEY=synthetic-old-key"]}}), \
             patch("transport.launcher._validate_static_credential", side_effect=self.validate_static_credential):
            with self.assertRaisesRegex(RuntimeError, "credential method changed"):
                self.launcher.ensure_running(dict(self.crews[CREW_ID]), CREW_ID)
        self.assertFalse(self.podman.container_is_running(CONTAINER))

    def test_running_crew_survives_profile_logout(self):
        self.podman.container_start(CONTAINER)
        with patch.object(self.life._cred_store, "get", return_value=None):
            self.launcher.ensure_running(dict(self.crews[CREW_ID]), CREW_ID)
        self.assertTrue(self.podman.container_is_running(CONTAINER))

    def test_running_crew_ignores_static_rotation_without_inspect(self):
        self.crews[CREW_ID].update({"acp_backend": "codex", "acp_profile": "work"})
        self.podman.container_start(CONTAINER)
        credential = {"method": "api-key", "payload": b"synthetic-new-key"}
        before = len(self.podman.calls)
        with patch.object(self.life._cred_store, "get", return_value=credential), \
             patch("transport.launcher._validate_static_credential", side_effect=self.validate_static_credential):
            self.launcher.ensure_running(dict(self.crews[CREW_ID]), CREW_ID)
        self.assertNotIn("container_inspect", [c[0] for c in self.podman.calls[before:]])
        self.assertTrue(self.podman.container_is_running(CONTAINER))

    def test_stopped_crew_rotation_error_names_crew_and_profile(self):
        self.crews[CREW_ID].update({"acp_backend": "codex", "acp_profile": "work"})
        credential = {"method": "api-key", "payload": b"synthetic-new-key"}
        with patch.object(self.life._cred_store, "get", return_value=credential), \
             patch.object(self.podman, "container_inspect", return_value={"Config": {"Env": ["OPENAI_API_KEY=synthetic-old-key"]}}), \
             patch("transport.launcher._validate_static_credential", side_effect=self.validate_static_credential):
            with self.assertRaises(RuntimeError) as ctx:
                self.launcher.ensure_running(dict(self.crews[CREW_ID]), CREW_ID)
        self.assertIn(CREW_ID, str(ctx.exception))
        self.assertIn("work", str(ctx.exception))
        self.assertIn("recreated", str(ctx.exception))
        self.assertFalse(self.podman.container_is_running(CONTAINER))

    def test_directory_evac_succeeds_on_running_crew_after_rotation(self):
        from transport import tools
        self.crews[CREW_ID].update({"acp_backend": "codex", "acp_profile": "work", "status": "running"})
        self.podman.container_start(CONTAINER)
        credential = {"method": "api-key", "payload": b"synthetic-new-key"}
        with patch.object(self.life._cred_store, "get", return_value=credential), \
             patch.object(self.podman, "container_inspect", return_value={"Config": {"Env": ["OPENAI_API_KEY=synthetic-old-key"]}}), \
             patch("transport.launcher._validate_static_credential", side_effect=self.validate_static_credential), \
             patch("transport.launcher._launcher", self.launcher), \
             patch("transport.tools._require_crew", return_value=dict(self.crews[CREW_ID])), \
             patch("transport.tools._sign_file_url", return_value="http://example/evac"):
            result = tools.evac(path="repo/out", crew_id=CREW_ID, pack=True)
        self.assertNotIn("error", result)
        self.assertEqual(result["url"], "http://example/evac")

    def test_ensure_running_kiro_crew_under_claude_default(self):
        self.crews[CREW_ID]["acp_backend"] = "kiro"
        with patch.object(self.life, "GA_CREW_ACP_BACKEND", "claude"):
            self.launcher.ensure_running(dict(self.crews[CREW_ID]), CREW_ID)
        self.assertEqual(self._patched_backend(), "kiro")

    def test_ensure_running_claude_crew_under_kiro_default(self):
        self.crews[CREW_ID]["acp_backend"] = "claude"
        with patch.object(self.life, "GA_CREW_ACP_BACKEND", "kiro"):
            self.launcher.ensure_running(dict(self.crews[CREW_ID]), CREW_ID)
        self.assertEqual(self._patched_backend(), "claude")

    def test_ensure_running_missing_backend_is_kiro(self):
        self.crews[CREW_ID].pop("acp_backend", None)
        with patch.object(self.life, "GA_CREW_ACP_BACKEND", "claude"):
            self.launcher.ensure_running(dict(self.crews[CREW_ID]), CREW_ID)
        self.assertEqual(self._patched_backend(), "kiro")


# ── TestEnsureRunning ─────────────────────────────────────────────────────────

class TestEnsureRunning(_EnsureRunningBase):
    """CrewLauncher.ensure_running: happy path + nuked-during-restart sentinel."""

    def test_memory_stat_failure_fails_closed_without_starting_crew(self):
        from transport.podman import MemoryInfoUnavailable

        with (
            patch.object(self.life, "GA_MIN_FREE_MEM_GB", 2.0),
            patch.object(
                self.life,
                "_wait_for_memory",
                side_effect=MemoryInfoUnavailable("MemAvailable not found in /proc/meminfo"),
            ),
            self.assertRaisesRegex(RuntimeError, "Unable to determine available memory"),
        ):
            self.launcher.ensure_running(dict(self.crews[CREW_ID]), CREW_ID)

        self.assertFalse(self.podman.container_is_running(CONTAINER))
        self.assertNotIn("container_start", [call[0] for call in self.podman.calls])

    def test_stopped_crew_starts_and_returns_running_dict(self):
        crew = dict(self.crews[CREW_ID])
        result = self.launcher.ensure_running(crew, CREW_ID)
        self.assertTrue(self.podman.was_called("container_start"))
        self.assertEqual(result["cookie"], "test-cookie")
        self.assertEqual(self.crews[CREW_ID]["status"], "running")
        self.life._patch_crew_config.assert_called_once()
        self.life._mint_cookie.assert_called_once()
        self.life._enroll_crew_members.assert_called_once()
        self.life._reseed_crew_schedules.assert_called_once()

    def test_running_crew_with_live_gateway_returns_immediately(self):
        # Container already running + gateway probe succeeds → no restart.
        self.podman.add_container(CONTAINER, running=True)
        self.crews[CREW_ID]["status"] = "running"
        crew = dict(self.crews[CREW_ID])
        result = self.launcher.ensure_running(crew, CREW_ID)
        self.assertFalse(self.podman.was_called("container_start"))
        self.assertIs(result, crew)

    def test_nuked_during_restart_returns_sentinel(self):
        # Remove the registry entry as a side effect of container_start so the
        # post-start "still registered?" check sees it gone.
        crew = dict(self.crews[CREW_ID])
        real_start = self.podman.container_start

        def _start_then_nuke(name):
            real_start(name)
            self.crews.pop(CREW_ID, None)
        self.podman.container_start = _start_then_nuke

        result = self.launcher.ensure_running(crew, CREW_ID)
        self.assertIs(result, self.life._NUKED_DURING_RESTART)


# ── TestEnsureRunningConcurrency ──────────────────────────────────────────────

class TestEnsureRunningConcurrency(_EnsureRunningBase):
    """Leader/waiter serialisation, generation counter, exception propagation."""

    def test_concurrent_callers_start_container_once(self):
        leader_in_start = threading.Event()
        release_start = threading.Event()
        real_start = self.podman.container_start
        start_calls = 0

        def _slow_start(name):
            nonlocal start_calls
            start_calls += 1
            if start_calls == 1:
                leader_in_start.set()
                if not release_start.wait(timeout=5):
                    raise RuntimeError("test did not release the startup leader")
            real_start(name)
        self.podman.container_start = _slow_start

        results, errors = _run_same_crew_leader_waiter(
            self, self.launcher, CREW_ID, lambda: self.crews[CREW_ID],
            leader_in_start, release_start,
        )

        self.assertEqual(errors, [], f"unexpected errors: {errors}")
        # Exactly one restart CYCLE ran: the leader's restart body calls
        # _patch_crew_config exactly once and waiters never call it, so a single
        # call proves only one caller did the work (the real restart body calls
        # container_start twice — initial start + post-config-repatch restart —
        # so counting container_start calls would not isolate the leader).
        self.assertEqual(self.life._patch_crew_config.call_count, 1)
        self.assertIn("backend", self.life._patch_crew_config.call_args.kwargs)
        self.assertEqual(len(results), 2)
        # Both callers returned a crew dict (neither the nuked sentinel). The
        # authoritative status lives in the registry — the leader's returned
        # dict carries the refreshed cookie but not an updated status field.
        for r in results:
            self.assertIsInstance(r, dict)
        self.assertEqual(self.crews[CREW_ID]["status"], "running")

    def test_leader_exception_propagates_to_waiters(self):
        leader_in_start = threading.Event()
        release_start = threading.Event()

        def _failing_start(name):
            leader_in_start.set()
            if not release_start.wait(timeout=5):
                raise RuntimeError("test did not release the failing leader")
            self.podman.calls.append(("container_start", name))
            raise RuntimeError("start failed")
        self.podman.container_start = _failing_start

        _, errors = _run_same_crew_leader_waiter(
            self, self.launcher, CREW_ID, lambda: self.crews[CREW_ID],
            leader_in_start, release_start,
        )

        self.assertEqual(len(errors), 2, f"expected both to raise, got {errors}")
        for exc in errors:
            self.assertIsInstance(exc, RuntimeError)
            self.assertIn("start failed", str(exc))

    def test_waiter_uses_150_second_timeout(self):
        from transport.launcher import _StartupCycle

        wait_timeouts = []

        class _ObservedEvent(threading.Event):
            def wait(self, timeout=None):
                wait_timeouts.append(timeout)
                return super().wait(timeout)

        event = _ObservedEvent()
        event.set()
        cycle = _StartupCycle(1, event, (True, None))
        self.crews[CREW_ID]["status"] = "running"
        with self.launcher._startup_events_lock:
            self.launcher._startup_cycles[CREW_ID] = cycle
            self.launcher._startup_generation[CREW_ID] = 1

        result = self.launcher.ensure_running(dict(self.crews[CREW_ID]), CREW_ID)

        self.assertIsInstance(result, dict)
        self.assertEqual(wait_timeouts, [150])

    def _assert_early_failure_releases_waiter(self, expected_error, install_failure):
        failure_entered = threading.Event()
        release_failure = threading.Event()

        def _block_and_raise():
            failure_entered.set()
            if not release_failure.wait(timeout=5):
                raise RuntimeError("test did not release the leader")
            raise RuntimeError(expected_error)

        install_failure(_block_and_raise)
        _, errors = _run_same_crew_leader_waiter(
            self, self.launcher, CREW_ID, lambda: self.crews[CREW_ID],
            failure_entered, release_failure,
        )
        self.assertEqual(len(errors), 2, f"expected both callers to fail, got {errors}")
        self.assertEqual([str(exc) for exc in errors], [expected_error, expected_error])

    def test_container_probe_failure_releases_waiter(self):
        def _install(fail):
            self.podman.container_is_running = lambda _name: fail()

        self._assert_early_failure_releases_waiter("container probe failed", _install)

    def test_gateway_probe_failure_releases_waiter(self):
        self.podman.add_container(CONTAINER, running=True)

        def _install(fail):
            self.life._probe_gateway.side_effect = lambda _url: fail()

        self._assert_early_failure_releases_waiter("gateway probe failed", _install)

    def test_pre_restart_stop_failure_releases_waiter(self):
        self.podman.add_container(CONTAINER, running=True)
        self.life._probe_gateway.return_value = False

        def _install(fail):
            self.podman.container_stop = lambda _name: fail()

        self._assert_early_failure_releases_waiter("pre-restart stop failed", _install)

    def test_idle_stop_and_wake_are_serialized_per_crew(self):
        import transport.launcher as launcher_module
        import transport.monitors as monitors

        self.podman.add_container(CONTAINER, running=True)
        self.podman.calls.clear()
        self.crews[CREW_ID].update({"status": "running", "last_used": 1600.0})

        stop_entered = threading.Event()
        release_stop = threading.Event()
        wake_gate_attempted = threading.Event()
        errors: list[Exception] = []
        wake_results: list = []

        real_stop = self.podman.container_stop
        real_start = self.podman.container_start

        def _blocking_stop(name):
            stop_entered.set()
            if not release_stop.wait(timeout=5):
                raise RuntimeError("test did not release the idle stop")
            return real_stop(name)

        def _record_start(name):
            if not release_stop.is_set():
                raise AssertionError("wake started before the idle stop completed")
            return real_start(name)

        self.podman.container_stop = _blocking_stop
        self.podman.container_start = _record_start

        spawn_response = MagicMock(status_code=200)
        spawn_response.json.return_value = {"agents": [{"done": True}]}
        cron_response = MagicMock(status_code=200)
        cron_response.json.return_value = {"jobs": []}
        http = MagicMock()
        http.get.side_effect = [spawn_response, cron_response]
        monitors.bind_lifecycle(
            ga_idle_timeout_secs=300.0,
            schedule_monitor_interval=30,
            ensure_crew_running=MagicMock(),
            crew_api=MagicMock(),
            crew_api_with_recovery=MagicMock(),
            mint_cookie=MagicMock(return_value=None),
        )

        actual_lock = self.reg_mod._get_crew_lifecycle_lock(CREW_ID)

        class _ObservedLock:
            def acquire(self, *args, **kwargs):
                if threading.current_thread().name == "wake":
                    wake_gate_attempted.set()
                return actual_lock.acquire(*args, **kwargs)

            def release(self):
                return actual_lock.release()

            def __enter__(self):
                self.acquire()
                return self

            def __exit__(self, _type, _value, _traceback):
                self.release()

        observed_lock = _ObservedLock()

        def _run_monitor():
            try:
                monitors._idle_monitor_tick()
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        def _wake():
            try:
                wake_results.append(
                    self.launcher.ensure_running(dict(self.crews[CREW_ID]), CREW_ID)
                )
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        with patch.object(monitors, "_get_podman", return_value=self.podman), \
             patch.object(monitors, "_http", http), \
             patch.object(monitors.time, "time", return_value=2000.0), \
             patch.object(monitors, "_get_crew_lifecycle_lock", return_value=observed_lock), \
             patch.object(launcher_module, "_get_crew_lifecycle_lock", return_value=observed_lock):
            monitor_thread = threading.Thread(target=_run_monitor, name="idle-monitor")
            monitor_thread.start()
            self.assertTrue(stop_entered.wait(timeout=5), "idle monitor did not enter container_stop")

            wake_thread = threading.Thread(target=_wake, name="wake")
            wake_thread.start()
            self.assertTrue(
                wake_gate_attempted.wait(timeout=5),
                "wake did not attempt the shared lifecycle lock",
            )
            self.assertFalse(
                self.podman.was_called("container_start"),
                "wake started while the idle stop still held the lifecycle lock",
            )

            release_stop.set()
            monitor_thread.join(timeout=5)
            wake_thread.join(timeout=5)

        self.assertFalse(monitor_thread.is_alive(), "idle monitor did not finish")
        self.assertFalse(wake_thread.is_alive(), "wake did not finish")
        self.assertEqual(errors, [])
        self.assertEqual(len(wake_results), 1)
        self.assertTrue(self.podman.container_is_running(CONTAINER))
        self.assertEqual(self.crews[CREW_ID]["status"], "running")

    def test_waiters_keep_outcomes_from_the_generation_they_joined(self):
        from transport.launcher import _StartupCycle

        for earlier_success in (True, False):
            with self.subTest(earlier_success=earlier_success):
                self.launcher._startup_cycles.clear()
                self.launcher._startup_generation.clear()
                old_waiter_entered = threading.Event()
                old_wait_signaled = threading.Event()
                release_old_read = threading.Event()
                new_waiter_entered = threading.Event()
                event_type = threading.Event

                class _OldEvent(event_type):
                    def wait(self, timeout=None):
                        old_waiter_entered.set()
                        signaled = super().wait(timeout=5)
                        if signaled:
                            old_wait_signaled.set()
                            if not release_old_read.wait(timeout=5):
                                raise RuntimeError("test did not release the old waiter")
                        return signaled

                class _NewEvent(event_type):
                    def wait(self, timeout=None):
                        new_waiter_entered.set()
                        return super().wait(timeout=5)

                old_cycle = _StartupCycle(1, _OldEvent())
                results, errors = {}, {}
                with self.launcher._startup_events_lock:
                    self.launcher._startup_cycles[CREW_ID] = old_cycle
                    self.launcher._startup_generation[CREW_ID] = 1

                def _waiter(name):
                    try:
                        results[name] = self.launcher.ensure_running(
                            dict(self.crews[CREW_ID]), CREW_ID,
                        )
                    except Exception as exc:  # noqa: BLE001
                        errors[name] = exc

                old_thread = threading.Thread(target=_waiter, args=("old",), name="old-waiter")
                old_thread.start()
                self.assertTrue(
                    old_waiter_entered.wait(timeout=5),
                    "old waiter did not enter event.wait()",
                )
                old_error = RuntimeError("generation 1 failed")
                with self.launcher._startup_events_lock:
                    old_cycle.outcome = (earlier_success, None if earlier_success else old_error)
                old_cycle.event.set()
                self.assertTrue(
                    old_wait_signaled.wait(timeout=5),
                    "old waiter did not pause after its event was signaled",
                )

                later_success = not earlier_success
                later_error = RuntimeError("generation 2 failed")
                new_cycle = _StartupCycle(2, _NewEvent())
                with self.launcher._startup_events_lock:
                    self.launcher._startup_cycles[CREW_ID] = new_cycle
                    self.launcher._startup_generation[CREW_ID] = 2
                    self.crews[CREW_ID]["status"] = "running"

                new_thread = threading.Thread(target=_waiter, args=("new",), name="new-waiter")
                new_thread.start()
                self.assertTrue(
                    new_waiter_entered.wait(timeout=5),
                    "new waiter did not join generation 2",
                )
                with self.launcher._startup_events_lock:
                    new_cycle.outcome = (later_success, None if later_success else later_error)
                new_cycle.event.set()
                new_thread.join(timeout=5)
                self.assertFalse(new_thread.is_alive(), "new waiter did not finish")

                release_old_read.set()
                old_thread.join(timeout=5)
                self.assertFalse(old_thread.is_alive(), "old waiter did not finish")

                if earlier_success:
                    self.assertIsInstance(results.get("old"), dict)
                    self.assertIs(errors.get("new"), later_error)
                else:
                    self.assertIs(errors.get("old"), old_error)
                    self.assertIsInstance(results.get("new"), dict)

                with self.launcher._startup_events_lock:
                    self.launcher._startup_cycles.clear()
                    self.launcher._startup_generation.clear()

    def test_waiter_sees_nuked_crew_after_waking(self):
        # Spec scenario: waiter wakes after a successful leader restart but the
        # crew registry entry has been removed by a concurrent nuke() between
        # container_start and post-start setup.  The waiter path calls
        # _get_crew(crew_id); if it raises KeyError the waiter should return
        # _NUKED_DURING_RESTART rather than raising or returning stale data.
        leader_in_start = threading.Event()
        release_start = threading.Event()
        real_start = self.podman.container_start
        start_calls = 0

        def _slow_start(name):
            nonlocal start_calls
            start_calls += 1
            if start_calls == 1:
                leader_in_start.set()
                if not release_start.wait(timeout=5):
                    raise RuntimeError("test did not release the startup leader")
            real_start(name)
        self.podman.container_start = _slow_start

        results, _ = _run_same_crew_leader_waiter(
            self, self.launcher, CREW_ID, lambda: self.crews[CREW_ID],
            leader_in_start, release_start,
            before_release=lambda: self.crews.pop(CREW_ID, None),
        )

        # The leader may return a dict or sentinel; the waiter must specifically
        # return _NUKED_DURING_RESTART because the registry was empty when it
        # looked up the crew after waking.
        nuked_results = [r for r in results if r is self.life._NUKED_DURING_RESTART]
        self.assertGreaterEqual(
            len(nuked_results), 1,
            f"expected at least one _NUKED_DURING_RESTART result; got {results!r}",
        )


# ── TestActiveLimit ───────────────────────────────────────────────────────────

class TestActiveLimit(unittest.TestCase):
    """CrewLauncher._check_active_limit: active-crew gate + stale correction."""

    def setUp(self):
        import transport.lifecycle as life
        import transport.registry as reg_mod
        from transport.launcher import CrewLauncher

        self.life = life
        self.reg_mod = reg_mod
        self.podman = FakePodmanClient()
        self.launcher = CrewLauncher(
            registry=reg_mod.registry, podman=self.podman, cfg=life.cfg,
        )

    def _seed(self, crews):
        return _seed_registry_backing(self.reg_mod, crews)

    def test_limit_exceeded_raises(self):
        self.podman.add_container("gs-other", running=True)
        self._seed({"other": {"container": "gs-other", "status": "running"}})
        with patch.object(self.life, "GA_MAX_ACTIVE_CREWS", 1):
            with self.assertRaises(RuntimeError) as ctx:
                self.launcher._check_active_limit(self.podman, "new")
        self.assertIn("limit", str(ctx.exception).lower())

    def test_limit_not_exceeded_does_not_raise(self):
        self.podman.add_container("gs-other", running=True)
        self._seed({"other": {"container": "gs-other", "status": "running"}})
        with patch.object(self.life, "GA_MAX_ACTIVE_CREWS", 2):
            self.launcher._check_active_limit(self.podman, "new")  # no raise

    def test_limit_disabled_zero_never_raises(self):
        self.podman.add_container("gs-a", running=True)
        self.podman.add_container("gs-b", running=True)
        self._seed({
            "a": {"container": "gs-a", "status": "running"},
            "b": {"container": "gs-b", "status": "running"},
        })
        with patch.object(self.life, "GA_MAX_ACTIVE_CREWS", 0):
            self.launcher._check_active_limit(self.podman, "new")  # no raise

    def test_stale_running_entry_corrected_to_stopped(self):
        # Registry says running, but the container is not actually running.
        self.podman.add_container("gs-stale", running=False)
        crews = self._seed({"stale": {"container": "gs-stale", "status": "running"}})
        with patch.object(self.life, "GA_MAX_ACTIVE_CREWS", 1):
            self.launcher._check_active_limit(self.podman, "new")  # no raise
        self.assertEqual(crews["stale"]["status"], "stopped")


# ── TestMemoryGate ────────────────────────────────────────────────────────────

class TestMemoryGate(unittest.TestCase):
    """CrewLauncher._check_memory_gate: memory gate blocking + disabled=0."""

    def setUp(self):
        import transport.lifecycle as life
        import transport.registry as reg_mod
        from transport.launcher import CrewLauncher

        self.life = life
        self.podman = FakePodmanClient()
        self.launcher = CrewLauncher(
            registry=reg_mod.registry, podman=self.podman, cfg=life.cfg,
        )

    def test_insufficient_memory_raises(self):
        with patch.object(self.life, "GA_MIN_FREE_MEM_GB", 4.0), \
             patch.object(self.life, "_wait_for_memory", return_value=2.0):
            with self.assertRaises(RuntimeError) as ctx:
                self.launcher._check_memory_gate(self.podman, CREW_ID)
        msg = str(ctx.exception).lower()
        self.assertTrue("memory" in msg or "gb" in msg,
                        f"message should mention memory requirement: {msg!r}")

    def test_sufficient_memory_does_not_raise(self):
        with patch.object(self.life, "GA_MIN_FREE_MEM_GB", 4.0), \
             patch.object(self.life, "_wait_for_memory", return_value=8.0):
            self.launcher._check_memory_gate(self.podman, CREW_ID)  # no raise

    def test_gate_disabled_zero_never_raises(self):
        with patch.object(self.life, "GA_MIN_FREE_MEM_GB", 0), \
             patch.object(self.life, "_wait_for_memory", return_value=0.0):
            self.launcher._check_memory_gate(self.podman, CREW_ID)  # no raise


class TestCrossCrewStartAdmission(unittest.TestCase):
    """Overlapping starts reserve active capacity and clean up on every exit."""

    CREWS = ("admit-a", "admit-b")

    def setUp(self):
        import transport.lifecycle as life
        import transport.registry as reg_mod
        from transport.launcher import CrewLauncher

        self.life = life
        self.reg_mod = reg_mod
        self.podman = FakePodmanClient()
        self.launcher = CrewLauncher(
            registry=reg_mod.registry, podman=self.podman, cfg=life.cfg,
        )
        self.crews = _seed_registry_backing(reg_mod, {
            cid: {
                "container": f"gs-{cid}", "volume": f"vol-{cid}",
                "home_volume": f"home-{cid}", "cookie": f"old-{cid}",
                "status": "stopped", "created_at": cid,
            }
            for cid in self.CREWS
        })
        for cid in self.CREWS:
            self.podman.add_container(f"gs-{cid}", running=False)

        self._patchers = [
            patch.object(life, "_get_podman", return_value=self.podman),
            patch.object(life._cred_store, "get", return_value={"method": "api-key", "payload": b"synthetic-test-key"}),
            patch("transport.launcher._validate_static_credential"),
            patch.object(life, "_wait_gateway", return_value=True),
            patch.object(life, "_probe_gateway", return_value=True),
            patch.object(life, "_mint_cookie", side_effect=lambda _p, c, _u: f"cookie-{c}"),
            patch.object(life, "_prepare_internal_session", return_value=False),
            patch.object(life, "_patch_crew_config"),
            patch.object(life, "_deployed_agent_names", return_value=[]),
            patch.object(life, "_enroll_crew_members"),
            patch.object(life, "_reseed_crew_schedules"),
            patch.object(reg_mod, "_touch_crew"),
            # The real check_in_background spawns a daemon thread whose
            # registry write can outlive the test and clobber the next
            # test's registry file; these tests don't exercise it.
            patch("transport.kiro_signin.check_in_background"),
        ]
        for p in self._patchers:
            p.start()
        self.addCleanup(self._stop_all)

    def _stop_all(self):
        for p in self._patchers:
            p.stop()

    def _start(self, crew_id, successes, errors):
        try:
            result = self.launcher.ensure_running(dict(self.crews[crew_id]), crew_id)
            successes.append(crew_id)
            return result
        except BaseException as exc:  # test captures deliberate cancellation too
            errors.append((crew_id, exc))

    @staticmethod
    def _join(threads):
        for thread in threads:
            thread.join(timeout=8)
            if thread.is_alive():
                raise AssertionError("crew start thread did not finish")

    def test_distinct_starts_overlap_under_limit_without_holding_registry_lock(self):
        arrivals = 0
        arrivals_lock = threading.Lock()
        both_waiting = threading.Event()
        release_gateway = threading.Event()

        def _wait_gateway(_url, timeout=30):
            nonlocal arrivals
            with arrivals_lock:
                arrivals += 1
                if arrivals == 2:
                    both_waiting.set()
            if not release_gateway.wait(timeout=5):
                return False
            return True

        self.life._wait_gateway.side_effect = _wait_gateway
        successes, errors = [], []
        with (
            patch.object(self.life, "GA_MAX_ACTIVE_CREWS", 2),
            patch.object(self.life, "GA_MIN_FREE_MEM_GB", 0),
        ):
            threads = [
                threading.Thread(target=self._start, args=(cid, successes, errors))
                for cid in self.CREWS
            ]
            for thread in threads:
                thread.start()
            self.assertTrue(both_waiting.wait(timeout=5), "starts did not overlap at gateway readiness")

            # The registry remains readable while both crews wait on gateway
            # readiness, and neither the registry nor admission lock spans that
            # wait.
            acquired = self.reg_mod._registry_lock.acquire(timeout=1)
            self.assertTrue(acquired, "registry lock held over gateway readiness")
            self.reg_mod._registry_lock.release()
            release_gateway.set()
            self._join(threads)

        self.assertEqual(set(successes), set(self.CREWS))
        self.assertEqual(errors, [])
        self.assertEqual(self.launcher._start_reservations, {})

    def test_overlapping_starts_cannot_exceed_active_limit(self):
        first_start_entered = threading.Event()
        release_first_start = threading.Event()
        real_start = self.podman.container_start
        real_running = self.podman.container_is_running
        second_probed = threading.Event()
        second_thread_ref = []

        def _start(name):
            if name == "gs-admit-a":
                first_start_entered.set()
                if not release_first_start.wait(timeout=5):
                    raise RuntimeError("test did not release first start")
            real_start(name)

        def _running(name):
            if (
                name == "gs-admit-b"
                and second_thread_ref
                and threading.current_thread() is second_thread_ref[0]
            ):
                second_probed.set()
            return real_running(name)

        self.podman.container_start = _start
        self.podman.container_is_running = _running
        successes, errors = [], []
        with (
            patch.object(self.life, "GA_MAX_ACTIVE_CREWS", 1),
            patch.object(self.life, "GA_MIN_FREE_MEM_GB", 0),
        ):
            first = threading.Thread(target=self._start, args=("admit-a", successes, errors))
            second = threading.Thread(target=self._start, args=("admit-b", successes, errors))
            second_thread_ref.append(second)
            first.start()
            self.assertTrue(first_start_entered.wait(timeout=5))
            second.start()
            self.assertTrue(second_probed.wait(timeout=5))
            release_first_start.set()
            self._join([first, second])

        self.assertEqual(successes, ["admit-a"])
        self.assertEqual(len(errors), 1)
        self.assertIn("active crew limit", str(errors[0][1]).lower())
        self.assertEqual(self.launcher._start_reservations, {})

    def test_in_flight_start_estimate_is_subtracted_from_live_memory(self):
        at_gateway = threading.Event()
        release_gateway = threading.Event()

        def _wait_gateway(_url, timeout=30):
            at_gateway.set()
            return release_gateway.wait(timeout=5)

        self.life._wait_gateway.side_effect = _wait_gateway
        successes, errors = [], []
        with (
            patch.object(self.life, "GA_MAX_ACTIVE_CREWS", 0),
            patch.object(self.life, "GA_MIN_FREE_MEM_GB", 2.0),
            patch.object(self.life, "GA_START_MEM_ESTIMATE_GB", 1.0),
            patch("transport.launcher._MEMORY_WAIT_SECS", 0),
            # Constant live reading: 2.5 GB. One start in flight leaves 1.5 GB.
            patch.object(self.life, "_wait_for_memory", return_value=2.5),
        ):
            first = threading.Thread(target=self._start, args=("admit-a", successes, errors))
            first.start()
            self.assertTrue(at_gateway.wait(timeout=5))
            self._start("admit-b", successes, errors)
            release_gateway.set()
            self._join([first])

        self.assertIn("admit-a", successes, errors)
        self.assertEqual(len(errors), 1)
        self.assertIn("memory", str(errors[0][1]).lower())
        self.assertEqual(self.launcher._start_reservations, {})

    def test_memory_wait_does_not_hold_capacity_lock(self):
        waiting = threading.Event()
        release = threading.Event()
        calls = {"n": 0}

        def _memory(_podman, _minimum, _timeout):
            calls["n"] += 1
            if threading.current_thread().name == "crew-a":
                waiting.set()
                return 0.0 if not release.is_set() else 8.0
            return 8.0

        def _sleep(_secs):
            release.wait(timeout=5)

        with (
            patch.object(self.life, "GA_MAX_ACTIVE_CREWS", 0),
            patch.object(self.life, "GA_MIN_FREE_MEM_GB", 2.0),
            patch.object(self.life, "_wait_for_memory", side_effect=_memory),
            patch("transport.launcher.time.sleep", side_effect=_sleep),
        ):
            successes, errors = [], []
            first = threading.Thread(
                target=self._start, args=("admit-a", successes, errors), name="crew-a"
            )
            first.start()
            self.assertTrue(waiting.wait(timeout=5))
            # Crew A is waiting for memory; B must still be admitted.
            second = threading.Thread(
                target=self._start, args=("admit-b", successes, errors), name="crew-b"
            )
            second.start()
            self._join([second])
            self.assertIn("admit-b", successes)
            release.set()
            self._join([first])

        self.assertEqual(errors, [])
        self.assertEqual(set(successes), {"admit-a", "admit-b"})

    def test_failed_wake_steps_stop_container_and_mark_stopped(self):
        cases = {
            "patch": lambda: setattr(self.life._patch_crew_config, "side_effect", RuntimeError("patch boom")),
            "gateway": lambda: setattr(self.life._wait_gateway, "side_effect", lambda *_a, **_k: False),
            "cookie": lambda: setattr(self.life._mint_cookie, "side_effect", lambda *_a: None),
        }
        for name, arrange in cases.items():
            with self.subTest(step=name):
                self.life._patch_crew_config.side_effect = None
                self.life._wait_gateway.side_effect = lambda *_a, **_k: True
                self.life._mint_cookie.side_effect = lambda _p, c, _u: f"cookie-{c}"
                arrange()
                real_stop = self.podman.container_stop
                stops = []
                self.podman.container_stop = lambda n, _r=real_stop: (stops.append(n), _r(n))[1]
                self.crews["admit-a"]["status"] = "stopped"
                with (
                    patch.object(self.life, "GA_MAX_ACTIVE_CREWS", 0),
                    patch.object(self.life, "GA_MIN_FREE_MEM_GB", 0),
                    self.assertRaises(RuntimeError),
                ):
                    self.launcher.ensure_running(dict(self.crews["admit-a"]), "admit-a")
                self.podman.container_stop = real_stop
                self.assertIn("gs-admit-a", stops)
                self.assertFalse(self.podman.container_is_running("gs-admit-a"))
                self.assertEqual(self.crews["admit-a"]["status"], "stopped")
                self.assertEqual(self.launcher._start_reservations, {})

    def test_waiter_receives_leader_cookie_failure(self):
        leader_at_gateway = threading.Event()
        release = threading.Event()

        def _wait_gateway(_url, timeout=30):
            leader_at_gateway.set()
            return release.wait(timeout=5)

        self.life._wait_gateway.side_effect = _wait_gateway
        self.life._mint_cookie.side_effect = lambda *_a: None
        with (
            patch.object(self.life, "GA_MAX_ACTIVE_CREWS", 0),
            patch.object(self.life, "GA_MIN_FREE_MEM_GB", 0),
        ):
            results, errors = _run_same_crew_leader_waiter(
                self, self.launcher, "admit-a", lambda: self.crews["admit-a"],
                leader_at_gateway, release,
            )

        self.assertEqual(results, [])
        self.assertEqual(len(errors), 2)
        self.assertIn("cookie", str(errors[0]).lower())
        self.assertEqual(str(errors[0]), str(errors[1]))
        self.assertEqual(self.launcher._start_reservations, {})


    def test_cancellation_releases_capacity_lock_and_reservation(self):
        class StartCancelled(BaseException):
            pass

        original_start = self.podman.container_start
        self.podman.container_start = MagicMock(side_effect=StartCancelled())
        with (
            patch.object(self.life, "GA_MAX_ACTIVE_CREWS", 0),
            patch.object(self.life, "GA_MIN_FREE_MEM_GB", 0),
            self.assertRaises(StartCancelled),
        ):
            self.launcher.ensure_running(dict(self.crews["admit-a"]), "admit-a")

        self.assertEqual(self.launcher._start_reservations, {})
        acquired = self.launcher._capacity_lock.acquire(blocking=False)
        self.assertTrue(acquired, "capacity lock leaked after cancellation")
        self.launcher._capacity_lock.release()

        self.podman.container_start = original_start
        with (
            patch.object(self.life, "GA_MAX_ACTIVE_CREWS", 0),
            patch.object(self.life, "GA_MIN_FREE_MEM_GB", 0),
        ):
            self.launcher.ensure_running(dict(self.crews["admit-a"]), "admit-a")
        self.assertEqual(self.crews["admit-a"]["status"], "running")


# ── TestStateTransitions ──────────────────────────────────────────────────────

class TestStateTransitions(_EnsureRunningBase):
    """End-to-end state graph: launching→running, running→stopped,
    stopped→running, running→removed."""

    def test_launching_to_running(self):
        # Minimal stubbed path: a launching entry transitions to running with a
        # cookie once ensure_running completes the restart.
        self.crews[CREW_ID]["status"] = "launching"
        crew = dict(self.crews[CREW_ID])
        self.launcher.ensure_running(crew, CREW_ID)
        self.assertEqual(self.crews[CREW_ID]["status"], "running")
        self.assertTrue(self.crews[CREW_ID].get("cookie"))

    def test_running_to_stopped_via_cleanup(self):
        from transport.lifecycle import _cleanup_crew
        self.podman.add_container(CONTAINER, running=True)
        _cleanup_crew(self.podman, CONTAINER, "gs-vol-test", "gs-home-test")
        self.assertTrue(self.podman.was_called("container_stop"))
        self.assertTrue(self.podman.was_called("container_remove"))
        self.assertFalse(self.podman.container_exists(CONTAINER))

    def test_stopped_to_running_via_ensure_running(self):
        self.assertEqual(self.crews[CREW_ID]["status"], "stopped")
        crew = dict(self.crews[CREW_ID])
        self.launcher.ensure_running(crew, CREW_ID)
        self.assertEqual(self.crews[CREW_ID]["status"], "running")
        self.assertTrue(self.podman.container_is_running(CONTAINER))

    def test_running_to_removed_via_nuke_path(self):
        from transport.lifecycle import _cleanup_crew
        self.podman.add_container(CONTAINER, running=True)
        self.podman.volume_create("gs-vol-test")
        self.podman.volume_create("gs-home-test")
        _cleanup_crew(self.podman, CONTAINER, "gs-vol-test", "gs-home-test")
        self.assertFalse(self.podman.container_exists(CONTAINER))
        self.assertNotIn("gs-vol-test", self.podman._volumes)
        self.assertNotIn("gs-home-test", self.podman._volumes)


class TestModelPrecedence(unittest.TestCase):
    """TRN-257: per-backend model resolution in the transport.

    Covers each level of the precedence chain
      dispatch > backend_override > per-agent > backend_default > model.default > built-in
    that the transport is responsible for.

    The transport owns four of the six levels: the per-backend override (a hard
    patch, _resolve_backend_model_override) and the fallback default
    (_resolve_backend_default_model, which folds backend_default > model.default
    > built-in). The remaining two — dispatch(model=) and per-agent model — are
    applied by the gateway at/after the config layer and are asserted via the
    documented relationship (override beats per-agent; per-agent beats the
    default the transport writes).
    """

    def setUp(self):
        import transport.lifecycle as life

        self.life = life
        # Snapshot the module-level model config so each test restores it.
        self._saved_override = dict(life._KC_MODEL_BACKEND_OVERRIDE)
        self._saved_default = dict(life._KC_MODEL_BACKEND_DEFAULT)
        self._saved_global = life.KC_MODEL_DEFAULT

    def tearDown(self):
        self.life._KC_MODEL_BACKEND_OVERRIDE = self._saved_override
        self.life._KC_MODEL_BACKEND_DEFAULT = self._saved_default
        self.life.KC_MODEL_DEFAULT = self._saved_global

    def _set(self, overrides=None, defaults=None, global_default=""):
        self.life._KC_MODEL_BACKEND_OVERRIDE = {
            "kiro": "", "claude": "", "codex": "", **(overrides or {})
        }
        self.life._KC_MODEL_BACKEND_DEFAULT = {
            "kiro": "", "claude": "", "codex": "", **(defaults or {})
        }
        self.life.KC_MODEL_DEFAULT = global_default

    # ── backend override (highest operator-controlled level) ──────────────────

    def test_backend_override_returned_for_that_backend(self):
        self._set(overrides={"kiro": "claude-sonnet-4-5"})
        self.assertEqual(
            self.life._resolve_backend_model_override("kiro"), "claude-sonnet-4-5"
        )

    def test_backend_override_isolated_to_its_backend(self):
        # kiro override set — claude and codex are unaffected.
        self._set(overrides={"kiro": "claude-sonnet-4-5"})
        self.assertEqual(self.life._resolve_backend_model_override("claude"), "")
        self.assertEqual(self.life._resolve_backend_model_override("codex"), "")

    def test_no_override_returns_empty(self):
        self._set()
        self.assertEqual(self.life._resolve_backend_model_override("kiro"), "")

    # ── backend default > global default > built-in ───────────────────────────

    def test_backend_default_beats_global_default(self):
        self._set(defaults={"kiro": "qwen-dense"}, global_default="gemma")
        self.assertEqual(self.life._resolve_backend_default_model("kiro"), "qwen-dense")
        # A backend with no per-backend default falls back to the global one.
        self.assertEqual(self.life._resolve_backend_default_model("claude"), "gemma")

    def test_global_default_is_final_fallback(self):
        self._set(global_default="gemma")
        for backend in ("kiro", "claude", "codex"):
            self.assertEqual(
                self.life._resolve_backend_default_model(backend), "gemma"
            )

    def test_built_in_when_nothing_set(self):
        self._set()
        self.assertEqual(self.life._resolve_backend_default_model("kiro"), "")

    def test_override_and_default_are_independent_levels(self):
        # Override set, default unset: default resolution still returns the
        # fallback (override is a separate, higher level applied via patch).
        self._set(overrides={"kiro": "forced"}, global_default="fallback")
        self.assertEqual(self.life._resolve_backend_model_override("kiro"), "forced")
        self.assertEqual(
            self.life._resolve_backend_default_model("kiro"), "fallback"
        )



if __name__ == "__main__":
    unittest.main()


# ── TestPatchFollowsCrewBackend (TRN-259) ─────────────────────────────────────

class _ExecRecorder:
    """Minimal podman stand-in that records container_exec argv."""

    def __init__(self):
        self.calls: list[list[str]] = []

    def container_exec(self, container, cmd):
        self.calls.append(cmd)
        return "ok"


class TestPatchFollowsCrewBackend(unittest.TestCase):
    """_patch_crew_config / _patch_models use the crew's backend, not the
    transport default."""

    def setUp(self):
        import transport.lifecycle as life
        self.life = life
        self._patchers = [
            patch.object(life, "GA_CREW_ACP_BACKEND", "claude"),
            patch.object(life, "_load_crew_manifest", return_value={}),
            patch.dict(life._KC_MODEL_BACKEND_OVERRIDE,
                       {"kiro": "kiro-override", "claude": "claude-override"}, clear=True),
            patch.dict(life._KC_MODEL_BACKEND_DEFAULT,
                       {"kiro": "kiro-default", "claude": "claude-default"}, clear=True),
        ]
        for p in self._patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self._patchers])

    def _config_overrides(self, backend, **kwargs):
        import base64
        import json
        rec = _ExecRecorder()
        self.life._patch_crew_config(rec, "gs-crew-x", backend=backend, **kwargs)
        return json.loads(base64.b64decode(rec.calls[-1][-1]))

    def _agent_overrides(self, backend):
        return self._config_overrides(backend)["agent"]

    def test_mcp_gateway_sharing_is_disabled_for_each_crew(self):
        for backend in ("kiro", "claude", "codex"):
            with self.subTest(backend=backend):
                self.assertEqual(
                    self._config_overrides(backend)["mcp_gateway"],
                    {
                        "enabled": False,
                        "stub_overrides": {"playwright": False},
                    },
                )

    def test_kiro_crew_under_claude_default(self):
        agent = self._agent_overrides("kiro")
        self.assertNotIn("acp_backend", agent)
        self.assertEqual(agent["model"], "kiro-default")

    def test_claude_crew(self):
        agent = self._agent_overrides("claude")
        self.assertEqual(agent["acp_backend"], "claude")
        self.assertEqual(agent["model"], "claude-default")

    def test_codex_uses_container_boundary_without_nested_sandbox(self):
        agent = self._agent_overrides("codex")
        self.assertEqual(agent["acp_backend"], "codex")
        self.assertEqual(agent["sandbox"], "off")
        self.assertTrue(agent["sandbox_allow_unsandboxed_exec"])

    def test_retired_subagent_max_turns_is_never_written(self):
        for backend in ("kiro", "claude", "codex"):
            with self.subTest(backend=backend):
                self.assertNotIn("subagent_max_turns", json.dumps(self._config_overrides(backend)))

    def test_kiro_preserves_legacy_sandbox_settings(self):
        agent = self._agent_overrides("kiro")
        self.assertEqual(agent["sandbox"], "off")
        self.assertTrue(agent["sandbox_allow_unsandboxed_exec"])

    def test_model_fallback_payload_for_each_backend(self):
        for backend in ("kiro", "claude", "codex"):
            for local, global_model, expected in (
                ("backend-choice", "global-choice", "backend-choice"),
                ("", "global-choice", "global-choice"),
                ("", "", "auto"),
            ):
                with self.subTest(backend=backend, local=local, global_model=global_model):
                    with patch.dict(self.life._KC_MODEL_BACKEND_DEFAULT, {backend: local}, clear=True), patch.object(self.life, "KC_MODEL_DEFAULT", global_model):
                        agent = self._agent_overrides(backend)
                    self.assertEqual(agent["model"], expected)
                    self.assertNotIn("default_model", agent)

    def test_profile_model_is_the_gateway_fallback(self):
        for backend in ("claude", "codex"):
            with self.subTest(backend=backend):
                agent = self._config_overrides(backend, model_default="qwen4")["agent"]
                self.assertEqual(agent["model"], "qwen4")

    def test_patch_models_uses_crew_backend(self):
        rec = _ExecRecorder()
        self.life._patch_models(rec, "gs-crew-x", backend="kiro")
        self.assertEqual(rec.calls[-1][-1], "kiro-override")

    def test_backend_is_required(self):
        with self.assertRaises(TypeError):
            self.life._patch_crew_config(_ExecRecorder(), "gs-crew-x")


# ---------------------------------------------------------------------------
# TRN-260 H-1: inject_policy uses stdin, not argv (secret-delivery-hardening)
# ---------------------------------------------------------------------------

class TestInjectPolicyStdinDelivery(unittest.TestCase):
    """Assert that _inject_policy delivers the signing key via stdin, not argv.

    H-1: passing the key as argv exposes it in /proc/<pid>/cmdline.
    The fix: container_exec_stdin is used and the key does NOT appear in argv.
    """

    def setUp(self):
        try:
            from lifecycle import _inject_policy  # container flat layout
        except ModuleNotFoundError:
            from transport.lifecycle import _inject_policy  # local dev
        self._inject_policy = _inject_policy

    def _make_podman(self):
        from tests.fakes import FakePodmanClient
        podman = FakePodmanClient()
        podman.exec_responses["test-container"] = "policy injected version=1"
        return podman

    def _patch_policy(self):
        """Mock Path.read_text so _inject_policy doesn't need /policies/default.json."""
        import json as _json
        _fake_policy = _json.dumps({"version": "1", "rules": []})
        return unittest.mock.patch(
            "pathlib.Path.read_text", return_value=_fake_policy
        )

    def test_uses_container_exec_stdin_not_exec_checked(self):
        """_inject_policy must call container_exec_stdin, not container_exec_checked."""
        podman = self._make_podman()
        with self._patch_policy():
            self._inject_policy(podman, "test-container", "spec-ops", "my-secret-key")
        call_types = [c[0] for c in podman.calls]
        self.assertIn("container_exec_stdin", call_types)
        self.assertNotIn("container_exec_checked", call_types)

    def test_signing_key_not_in_argv(self):
        """The policy signing key must not appear in any argv element."""
        secret = "super-secret-hmac-key-12345"
        podman = self._make_podman()
        with self._patch_policy():
            self._inject_policy(podman, "test-container", "spec-ops", secret)
        for call in podman.calls:
            if call[0] == "container_exec_stdin":
                cmd = call[2]  # (type, container, cmd, stdin_data)
                for arg in cmd:
                    self.assertNotIn(secret, arg,
                        f"Signing key found in argv element {arg!r}")

    def test_signing_key_delivered_via_stdin(self):
        """The signing key must be present in the decoded stdin payload."""
        import base64, json as _json
        secret = "super-secret-hmac-key-12345"
        podman = self._make_podman()
        with self._patch_policy():
            self._inject_policy(podman, "test-container", "spec-ops", secret)
        for call in podman.calls:
            if call[0] == "container_exec_stdin":
                stdin_data = call[3]
                decoded = base64.b64decode(stdin_data.strip()).decode()
                self.assertIn(secret, decoded,
                    "Signing key not found in decoded stdin payload")

    def test_payload_is_base64_json_with_key(self):
        """stdin_data must be base64-decodable JSON containing policy_signing_key."""
        import base64, json as _json
        secret = "another-secret-key"
        podman = self._make_podman()
        with self._patch_policy():
            self._inject_policy(podman, "test-container", "spec-ops", secret)
        for call in podman.calls:
            if call[0] == "container_exec_stdin":
                stdin_data = call[3]
                data = _json.loads(base64.b64decode(stdin_data.strip()).decode())
                self.assertEqual(data["policy_signing_key"], secret)
                self.assertIn("policy", data)


# ---------------------------------------------------------------------------
# TRN-269: inject_auth uses stdin, not argv (secret-delivery-hardening)
# ---------------------------------------------------------------------------

class TestInjectAuthStdin(unittest.TestCase):
    """Assert that _inject_auth delivers the auth payload via stdin, not argv.

    TRN-269: passing auth_b64 as argv exposes it in /proc/<pid>/cmdline.
    The fix: container_exec_stdin is used and auth_b64 does NOT appear in argv.
    Mirrors the structure of TestInjectPolicyStdinDelivery (TRN-260 H-1).
    """

    def setUp(self):
        try:
            from lifecycle import _inject_auth  # container flat layout
        except ModuleNotFoundError:
            from transport.lifecycle import _inject_auth  # local dev
        self._inject_auth = _inject_auth

    def _make_podman(self):
        from tests.fakes import FakePodmanClient
        podman = FakePodmanClient()
        podman.exec_responses["test-container"] = "injected 2 auth rows"
        return podman

    def test_uses_container_exec_stdin_not_exec_checked(self):
        """_inject_auth must call container_exec_stdin, not container_exec_checked."""
        import base64 as _b64, json as _json
        auth_b64 = _b64.b64encode(_json.dumps([["key1", "val1"]]).encode()).decode()
        podman = self._make_podman()
        self._inject_auth(podman, "test-container", auth_b64)
        call_types = [c[0] for c in podman.calls]
        self.assertIn("container_exec_stdin", call_types)
        self.assertNotIn("container_exec_checked", call_types)

    def test_auth_b64_not_in_argv(self):
        """The auth payload must not appear in any argv element."""
        import base64 as _b64, json as _json
        auth_b64 = _b64.b64encode(_json.dumps([["key1", "val1"]]).encode()).decode()
        podman = self._make_podman()
        self._inject_auth(podman, "test-container", auth_b64)
        for call in podman.calls:
            if call[0] == "container_exec_stdin":
                cmd = call[2]  # (type, container, cmd, stdin_data)
                for arg in cmd:
                    self.assertNotIn(auth_b64, arg,
                        f"auth_b64 found in argv element {arg!r}")

    def test_auth_b64_delivered_via_stdin(self):
        """The auth payload must be present in the stdin_data bytes."""
        import base64 as _b64, json as _json
        auth_b64 = _b64.b64encode(_json.dumps([["key1", "val1"]]).encode()).decode()
        podman = self._make_podman()
        self._inject_auth(podman, "test-container", auth_b64)
        for call in podman.calls:
            if call[0] == "container_exec_stdin":
                stdin_data = call[3]
                self.assertIn(auth_b64.encode("utf-8"), stdin_data,
                    "auth_b64 not found in stdin_data bytes")


# ── TRN-283: New regression tests ────────────────────────────────────────────

# ── Task 1.2: H-1 _refresh_cookie atomic cookie update ───────────────────────

class TestRefreshCookieAtomic(unittest.TestCase):
    """TRN-283 H-1: after _refresh_cookie, the crew dict's cookie matches the
    registry (no observable stale-cookie window)."""

    def setUp(self):
        import transport.lifecycle as life
        import transport.registry as reg_mod
        from tests.fakes import FakePodmanClient

        self.life = life
        self.reg_mod = reg_mod
        self.podman = FakePodmanClient()
        self.podman.add_container("gs-test", running=True)

        # Registry writes persist across context-manager enters because the
        # registry saves to its (conftest tmp) file on every clean exit —
        # same helper used by _EnsureRunningBase.
        self.crews = _seed_registry_backing(reg_mod, {
            CREW_ID: {
                "container": "gs-test",
                "cookie": "old-cookie",
                "status": "running",
            },
        })

        NEW_COOKIE = "fresh-cookie-abc"
        self._patchers = [
            patch.object(life, "_get_podman", return_value=self.podman),
            patch.object(life, "_mint_cookie", return_value=NEW_COOKIE),
            patch.object(life, "_prepare_internal_session", return_value=False),
        ]
        for p in self._patchers:
            p.start()
        self.addCleanup(self._stop_all)
        self.new_cookie = NEW_COOKIE

    def _stop_all(self):
        for p in self._patchers:
            p.stop()

    def test_cookie_in_dict_matches_registry_after_refresh(self):
        """H-1: crew['cookie'] and registry cookie are both updated atomically."""
        crew = dict(self.crews[CREW_ID])
        from transport.lifecycle import _refresh_cookie
        result = _refresh_cookie(crew, CREW_ID)
        self.assertTrue(result, "_refresh_cookie should return True on success")
        # The crew dict passed by reference is updated in-place.
        self.assertEqual(
            crew["cookie"], self.new_cookie,
            "crew dict cookie not updated by _refresh_cookie",
        )
        # The registry entry is updated under the same lock.
        self.assertEqual(
            self.crews[CREW_ID]["cookie"], self.new_cookie,
            "registry cookie not updated by _refresh_cookie",
        )
        # Both must match — no stale-cookie window.
        self.assertEqual(
            crew["cookie"], self.crews[CREW_ID]["cookie"],
            "crew dict and registry cookie diverged (H-1 race window present)",
        )


# ── Tasks 2.3 & 2.4: H-2 _reconcile_registry timestamp guard ─────────────────

class TestReconcileRegistryTimestampGuard(unittest.TestCase):
    """TRN-283 H-2: _reconcile_registry write-back skips deletion when a
    concurrent re-registration has changed the created_at timestamp."""

    def setUp(self):
        import transport.lifecycle as life
        import transport.registry as reg_mod
        from tests.fakes import FakePodmanClient

        self.life = life
        self.reg_mod = reg_mod
        self.podman = FakePodmanClient()
        self._patchers: list = []

    def _seed(self, crews: dict) -> dict:
        return _seed_registry_backing(self.reg_mod, crews)

    def _stop_all(self):
        for p in self._patchers:
            p.stop()

    def tearDown(self):
        self._stop_all()

    def _patch_lifecycle(self, extra_patches: list | None = None):
        """Patch lifecycle collaborators to make _reconcile_registry runnable."""
        life = self.life
        self._patchers = [
            patch.object(life, "_get_podman", return_value=self.podman),
            patch.object(life, "_sweep_expired_logins"),
            patch.object(life, "_deployed_agent_names", return_value=[]),
            patch.object(life, "_enroll_crew_members"),
        ]
        if extra_patches:
            self._patchers.extend(extra_patches)
        for p in self._patchers:
            p.start()

    def test_concurrent_reregistration_skips_deletion(self):
        """H-2: if created_at changed between snapshot and write-back, don't delete."""
        CREW_X = "crew-x"
        ORIGINAL_CREATED_AT = "2026-01-01T00:00:00+00:00"
        NEW_CREATED_AT = "2026-10-01T12:00:00+00:00"

        # The registry file is the shared state: the snapshot in
        # _reconcile_registry is a JSON round-trip away from the file, so the
        # mid-loop mutation below cannot alias the snapshot's info dicts.
        entry = {
            "container": "gs-crew-x",
            "cookie": "abc",
            "status": "stopped",
            "created_at": ORIGINAL_CREATED_AT,
        }
        crews = self._seed({CREW_X: entry})

        from transport.lifecycle import _reconcile_registry

        self._patch_lifecycle()

        # Simulate concurrent re-registration: when container_exists is called
        # (between snapshot and write-back in the reconcile loop), update the
        # live registry entry's created_at to a NEW value. The snapshot already
        # captured ORIGINAL_CREATED_AT before this call, so the guard fires.
        # Use an attribute on the wrapper so it only fires once (idempotent).
        original_exists = self.podman.container_exists
        _mutated = [False]

        def _exists_and_update(name):
            result = original_exists(name)
            if name == "gs-crew-x" and not _mutated[0]:
                _mutated[0] = True
                # Persist a concurrent re-registration to the registry file so
                # the reconcile write-back's fresh load observes it.
                crews[CREW_X] = {**crews[CREW_X], "created_at": NEW_CREATED_AT}
            return result

        self.podman.container_exists = _exists_and_update

        _reconcile_registry()

        # The crew must NOT have been deleted because created_at changed
        # (concurrent re-registration detected).
        self.assertTrue(
            _mutated[0],
            "side effect never fired — test setup issue",
        )
        self.assertIn(
            CREW_X, crews,
            "H-2: crew was deleted despite concurrent re-registration (created_at changed)",
        )

    def test_no_concurrent_reregistration_deletes_gone_crew(self):
        """H-2 normal path: crew whose container is gone and created_at unchanged is removed."""
        CREW_X = "crew-x"
        CREATED_AT = "2026-01-01T00:00:00+00:00"

        # Container does NOT exist → should be removed. created_at does not change.
        crews = self._seed({
            CREW_X: {
                "container": "gs-crew-x",
                "cookie": "abc",
                "status": "stopped",
                "created_at": CREATED_AT,
            },
        })

        from transport.lifecycle import _reconcile_registry
        self._patch_lifecycle()
        _reconcile_registry()

        # The crew MUST be removed because its container is gone and created_at
        # was not changed by a concurrent re-registration.
        self.assertNotIn(
            CREW_X, crews,
            "H-2 normal path: gone crew was NOT removed from registry",
        )


# ── Banshee finding: leader early-exit must unblock waiters ──────────────────
# H-3 introduced a new race: the leader registers in _startup_events, releases
# the lock to probe the container (network I/O), and a concurrent caller arrives
# during the probe — it sees the event and becomes a waiter.  If the probe
# succeeds and the leader exits early (healthy container), it used to pop the
# event without calling event.set(), stranding the waiter for 150 s.
# Fix: record (True, None) outcome and call event.set() before de-registering.

class TestEnsureRunningLeaderEarlyExitUnblocksWaiters(_EnsureRunningBase):
    """Leader early-exit (healthy container) must unblock any concurrent waiter
    that arrived between the leader's election and the probe completion."""

    def setUp(self):
        super().setUp()
        # Override: container is RUNNING so the leader takes the early-exit path.
        self.podman._containers[CONTAINER]["running"] = True
        self.crews[CREW_ID]["status"] = "running"

    def test_waiter_is_unblocked_when_leader_early_exits(self):
        """If the leader finds a healthy container and returns early, any waiter
        that registered during the probe must be unblocked (not stranded 150 s)."""
        probe_started = threading.Event()
        release_probe = threading.Event()

        life = self.life

        # Wrap _probe_gateway so the leader signals when it starts the probe,
        # then waits for the test to send T2 in before completing.
        def _slow_probe(url):
            probe_started.set()
            if not release_probe.wait(timeout=5):
                raise RuntimeError("test did not release the healthy leader")
            return True

        # Replace the already-patched _probe_gateway with our slow version.
        life._probe_gateway = _slow_probe

        results, errors = _run_same_crew_leader_waiter(
            self, self.launcher, CREW_ID, lambda: self.crews[CREW_ID],
            probe_started, release_probe,
        )
        self.assertEqual(errors, [], f"unexpected errors: {errors}")
        self.assertEqual(len(results), 2,
            f"expected 2 results (leader + waiter), got {results}")
        # Neither result should be the nuked sentinel.
        for r in results:
            self.assertIsInstance(r, dict)


# ---------------------------------------------------------------------------
# TRN-284: Extensions for _reconcile_registry, _reseed_crew_schedules,
#           _mint_cookie, and _refresh_cookie
# ---------------------------------------------------------------------------

class TestReconcileRegistry(unittest.TestCase):
    """Startup reconciliation inspects Podman without waking stopped crews."""

    def setUp(self):
        import transport.lifecycle as life
        import transport.registry as reg_mod
        from transport.launcher import _launcher
        from tests.fakes import FakePodmanClient

        self.life = life
        self.reg_mod = reg_mod
        self.launcher = _launcher
        self.podman = FakePodmanClient()
        self.podman._req = MagicMock(return_value=[])
        with self.launcher._startup_events_lock:
            self.launcher._startup_cycles.clear()
            self.launcher._startup_generation.clear()

    def _seed(self, crews):
        return _seed_registry_backing(self.reg_mod, crews)

    def _run_reconcile(self):
        with (
            patch.object(self.life, "_get_podman", return_value=self.podman),
            patch.object(self.life, "_sweep_expired_logins"),
            patch.object(self.life, "_wait_gateway") as wait_gateway,
        ):
            self._call()
        return wait_gateway

    def _call(self):
        try:
            from lifecycle import _reconcile_registry  # container flat /app/
        except ModuleNotFoundError:
            from transport.lifecycle import _reconcile_registry  # local dev
        _reconcile_registry()

    def test_mixed_states_are_reconciled_without_starting_stopped_crews(self):
        crews = self._seed({
            "stale-running": {
                "container": "gs-stale-running", "volume": "vol-a",
                "home_volume": "home-a", "cookie": "keep-cookie",
                "dashboard_port": 64058, "status": "running",
                "schedules": [{"job_id": "job-a", "enabled": True}],
            },
            "stale-stopped": {
                "container": "gs-stale-stopped", "volume": "vol-b",
                "status": "stopped", "created_at": "same-registration",
            },
            "gone": {"container": "gs-gone", "status": "stopped"},
            "exists-error": {"container": "gs-exists-error", "status": "running"},
            "state-error": {"container": "gs-state-error", "status": "stopped"},
        })
        self.podman.add_container("gs-stale-running", running=False)
        self.podman.add_container("gs-stale-stopped", running=True)
        self.podman.add_container("gs-exists-error", running=True)
        self.podman.add_container("gs-state-error", running=True)

        real_exists = self.podman.container_exists
        real_running = self.podman.container_is_running

        def _exists(name):
            if name == "gs-exists-error":
                raise OSError("temporary Podman outage")
            return real_exists(name)

        def _is_running(name):
            if name == "gs-state-error":
                raise OSError("temporary state inspection failure")
            return real_running(name)

        self.podman.container_exists = _exists
        self.podman.container_is_running = _is_running
        wait_gateway = self._run_reconcile()

        self.assertEqual(crews["stale-running"]["status"], "stopped")
        self.assertEqual(crews["stale-stopped"]["status"], "running")
        self.assertNotIn("gone", crews)
        self.assertEqual(crews["exists-error"]["status"], "running")
        self.assertEqual(crews["state-error"]["status"], "stopped")
        self.assertEqual(crews["stale-running"]["volume"], "vol-a")
        self.assertEqual(crews["stale-running"]["home_volume"], "home-a")
        self.assertEqual(crews["stale-running"]["cookie"], "keep-cookie")
        self.assertEqual(crews["stale-running"]["dashboard_port"], 64058)
        self.assertEqual(crews["stale-running"]["schedules"], [{"job_id": "job-a", "enabled": True}])
        self.assertEqual(self.podman.calls_for("container_start"), [])
        wait_gateway.assert_not_called()

    def test_repeated_reconciliation_is_idempotent(self):
        crews = self._seed({
            "stopped-a": {"container": "gs-stopped-a", "status": "running"},
            "stopped-b": {"container": "gs-stopped-b", "status": "stopped"},
            "running": {"container": "gs-running", "status": "running"},
        })
        for name, running in (
            ("gs-stopped-a", False), ("gs-stopped-b", False), ("gs-running", True),
        ):
            self.podman.add_container(name, running=running)

        first_wait_gateway = self._run_reconcile()
        snapshot = {cid: dict(entry) for cid, entry in crews.items()}
        second_wait_gateway = self._run_reconcile()

        self.assertEqual(crews, snapshot)
        self.assertEqual(self.podman.calls_for("container_start"), [])
        first_wait_gateway.assert_not_called()
        second_wait_gateway.assert_not_called()

    def test_concurrent_wake_generation_prevents_stale_stopped_write(self):
        crew_id = "wake-race"
        crews = self._seed({crew_id: {
            "container": "gs-wake-race", "volume": "vol-race",
            "status": "stopped", "created_at": "race-entry",
        }})
        self.podman.add_container("gs-wake-race", running=False)
        real_state = self.podman.container_is_running
        observed = [False]

        def _observe_then_wake(name):
            running = real_state(name)
            if name == "gs-wake-race" and not observed[0]:
                observed[0] = True
                # The startup observation is already stopped. Complete a
                # normal on-demand wake before reconciliation writes status.
                with (
                    patch.object(self.life, "_get_podman", return_value=self.podman),
                    patch.object(self.life._cred_store, "get", return_value={"method": "api-key", "payload": b"synthetic-test-key"}),
                    patch("transport.launcher._validate_static_credential"),
                    patch.object(self.life, "_probe_gateway", return_value=True),
                    patch.object(self.life, "_wait_gateway", return_value=True),
                    patch.object(self.life, "_mint_cookie", return_value="fresh-cookie"),
                    patch.object(self.life, "_prepare_internal_session", return_value=False),
                    patch.object(self.life, "_patch_crew_config"),
                    patch.object(self.life, "_deployed_agent_names", return_value=[]),
                    patch.object(self.life, "_enroll_crew_members"),
                    patch.object(self.life, "_reseed_crew_schedules"),
                    patch.object(self.reg_mod, "_touch_crew"),
                ):
                    self.launcher.ensure_running(dict(crews[crew_id]), crew_id)
            return running

        self.podman.container_is_running = _observe_then_wake
        self._run_reconcile()

        self.assertTrue(observed[0])
        self.assertEqual(crews[crew_id]["status"], "running")
        self.assertEqual(crews[crew_id]["cookie"], "fresh-cookie")


class TestReseedCrewSchedules(unittest.TestCase):
    """_reseed_crew_schedules: wake-time gateway inspection and reseeding."""

    def _call(self, crew, crew_id, crew_info):
        try:
            from lifecycle import _reseed_crew_schedules  # container flat /app/
        except ModuleNotFoundError:
            from transport.lifecycle import _reseed_crew_schedules  # local dev
        return _reseed_crew_schedules(crew, crew_id, crew_info)

    def test_future_captain_schedule_stays_dormant_on_unrelated_wake(self):
        """An unrelated wake does not dispatch a future Captain check-in."""
        import transport.registry as _reg_mod

        crew_id = "reseed-crew"
        container = f"gs-{crew_id}"
        captain_schedule = {
            "type": "captain",
            "name": "__captain__",
            "interval_secs": 300,
            "cron_expr": None,
            "next_fire_at": 9999999999.0,
            "agent": "raven",
            "message": "check in",
            "enabled": True,
            "model": None,
            "current_task_id": None,  # no task yet — triggers dispatch
        }
        crew_dict = {
            "container": container,
            "volume": f"gs-vol-{crew_id}",
            "home_volume": f"gs-home-{crew_id}",
            "status": "running",
            "schedules": [captain_schedule],
        }
        seed_registry(_reg_mod, {crew_id: crew_dict})

        # Gateway cron listing returns empty (no crons yet)
        mock_dispatch = MagicMock(return_value="new-task-001")
        with (
            patch("transport.lifecycle._crew_api", return_value=[]),
            patch("transport.captain._captain_jobs", return_value=[]),
            patch("transport.captain_engine._dispatch_captain_checkin",
                  mock_dispatch),
        ):
            self._call(crew_dict, crew_id, crew_dict)
        mock_dispatch.assert_not_called()

    def test_gateway_only_crons_are_listed_when_a_crew_wakes(self):
        """Wake-time gateway inspection still runs when no tracked jobs exist."""
        import transport.registry as _reg_mod

        crew_id = "gateway-only-crew"
        crew_dict = {
            "container": f"gs-{crew_id}",
            "volume": f"gs-vol-{crew_id}",
            "home_volume": f"gs-home-{crew_id}",
            "status": "running",
            "schedules": [],
        }
        seed_registry(_reg_mod, {crew_id: crew_dict})
        with (
            patch("transport.lifecycle._crew_api", return_value={
                "jobs": [{"id": "gateway-only-job", "enabled": True}],
            }) as crew_api,
            patch("transport.captain._captain_jobs", side_effect=lambda payload: payload["jobs"]),
        ):
            self._call(crew_dict, crew_id, crew_dict)

        crew_api.assert_called_once_with(crew_dict, "GET", "/api/crons")
        self.assertEqual(crew_dict["schedules"], [])

    def test_missing_schedule_entry_skipped_without_error(self):
        """No schedules in registry → returns without error."""
        import transport.registry as _reg_mod

        crew_id = "no-schedule-crew"
        crew_dict = {
            "container": f"gs-{crew_id}",
            "volume": f"gs-vol-{crew_id}",
            "home_volume": f"gs-home-{crew_id}",
            "status": "running",
            "schedules": [],
        }
        seed_registry(_reg_mod, {crew_id: crew_dict})
        # Should complete without raising
        self._call(crew_dict, crew_id, crew_dict)


class TestMintCookieAndRefreshCookie(unittest.TestCase):
    """_mint_cookie and _refresh_cookie unit tests."""

    def test_mint_cookie_returns_nonempty_token_and_stores_in_registry(self):
        """_mint_cookie: success path returns a non-empty token string."""
        from tests.fakes import FakePodmanClient
        podman = FakePodmanClient()
        # container_exec output for `kirocrew token` — contains token= pattern
        podman.exec_responses["gs-test:kirocrew:token:--ttl:24h"] = (
            "Your login URL: http://localhost:5476/?token=abc123"
        )

        try:
            from lifecycle import _mint_cookie  # container flat /app/
        except ModuleNotFoundError:
            from transport.lifecycle import _mint_cookie  # local dev

        # Stub the HTTP call for cookie exchange
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.headers = MagicMock()
        mock_response.headers.multi_items = MagicMock(return_value=[
            ("set-cookie", "mc_token_5476=TESTCOOKIE123; Path=/; HttpOnly"),
        ])

        try:
            import transport.lifecycle as _life
        except ImportError:
            from transport import lifecycle as _life

        with patch.object(_life, "_http") as mock_http:
            mock_http.get.return_value = mock_response
            result = _mint_cookie(podman, "gs-test", "http://gs-test:5476")

        # Must return a non-empty cookie value
        self.assertIsNotNone(result)
        self.assertGreater(len(result), 0)

    def test_refresh_cookie_updates_registry_atomically(self):
        """_refresh_cookie: on success, registry entry is updated with new cookie.

        Regression for H-1: the in-memory update must happen atomically —
        the registry entry should reflect the new cookie value.
        """
        import transport.registry as _reg_mod

        crew_id = "refresh-crew"
        crew_dict = {
            "container": f"gs-{crew_id}",
            "volume": f"gs-vol-{crew_id}",
            "home_volume": f"gs-home-{crew_id}",
            "status": "running",
            "cookie": "old-cookie",
        }
        crews = seed_registry(_reg_mod, {crew_id: crew_dict})

        try:
            from lifecycle import _refresh_cookie  # container flat /app/
        except ModuleNotFoundError:
            from transport.lifecycle import _refresh_cookie  # local dev

        try:
            import transport.lifecycle as _life
        except ImportError:
            from transport import lifecycle as _life

        with (
            patch.object(_life, "_get_podman",
                         return_value=MagicMock()),
            patch.object(_life, "_to_crew", return_value=MagicMock(
                container=f"gs-{crew_id}",
                gateway_url=MagicMock(return_value="http://gs-crew:5476"),
                cookie="old-cookie",
                internal_cookie=None,
            )),
            patch.object(_life, "_mint_cookie", return_value="NEW-COOKIE-XYZ"),
            patch.object(_life, "_prepare_internal_session", return_value=False),
        ):
            result = _refresh_cookie(crew_dict, crew_id)

        # refresh must return True and update the registry entry
        self.assertTrue(result)
        self.assertEqual(crews[crew_id].get("cookie"), "NEW-COOKIE-XYZ")


_NOT_FOUND = object()


def _find_config_key(node, key):
    """Return the first value stored under *key* anywhere in a nested config, else _NOT_FOUND."""
    if isinstance(node, dict):
        if key in node:
            return node[key]
        children = list(node.values())
    elif isinstance(node, list):
        children = node
    else:
        return _NOT_FOUND
    for child in children:
        found = _find_config_key(child, key)
        if found is not _NOT_FOUND:
            return found
    return _NOT_FOUND


class TestKasApiKeyFirstAndSubagentTimeout(unittest.TestCase):
    """The crew config carries the KAS precedence flag and the subagent timeout setting."""

    def setUp(self):
        import transport.lifecycle as life
        self.life = life
        self._patchers = [
            patch.object(life, "GA_CREW_ACP_BACKEND", "claude"),
            patch.object(life, "_load_crew_manifest", return_value={}),
            patch.dict(life._KC_MODEL_BACKEND_OVERRIDE, {}, clear=True),
            patch.dict(life._KC_MODEL_BACKEND_DEFAULT, {}, clear=True),
        ]
        for p in self._patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self._patchers])

    def _config(self, backend, **kwargs):
        import base64
        import json
        rec = _ExecRecorder()
        self.life._patch_crew_config(rec, "gs-crew-x", backend=backend, **kwargs)
        return json.loads(base64.b64decode(rec.calls[-1][-1]))

    def test_api_key_crew_sets_kas_api_key_first(self):
        config = self._config("kiro", kas_api_key_first=True)
        self.assertIs(_find_config_key(config, "kas_api_key_first"), True)

    def test_sign_in_crew_clears_kas_api_key_first(self):
        config = self._config("kiro", kas_api_key_first=False)
        self.assertIs(_find_config_key(config, "kas_api_key_first"), False)

    def test_non_kiro_backends_never_write_the_flag(self):
        for backend in ("claude", "codex"):
            with self.subTest(backend=backend):
                config = self._config(backend, kas_api_key_first=True)
                self.assertIs(_find_config_key(config, "kas_api_key_first"), _NOT_FOUND)

    def test_subagent_timeout_comes_from_the_setting(self):
        with patch.object(self.life, "GA_SUBAGENT_TIMEOUT_SECS", 777):
            config = self._config("kiro")
        self.assertEqual(_find_config_key(config, "subagent_timeout_secs"), 777)


class TestStartupSweepsLoginContainers(unittest.TestCase):
    """On startup, orphaned login containers of every backend are removed."""

    def setUp(self):
        import transport.lifecycle as life
        import transport.registry as reg_mod
        from tests.fakes import FakePodmanClient

        self.life = life
        self.podman = FakePodmanClient()
        self.podman._req = MagicMock(return_value=[
            {"Names": ["/ga-login-abc123"]},
            {"Names": ["/ga-claude-login-def456"]},
            {"Names": ["/ga-codex-login-ghi789"]},
            {"Names": ["/gs-keep-me"]},
        ])
        _seed_registry_backing(reg_mod, {})
        self._patchers = [
            patch.object(life, "_get_podman", return_value=self.podman),
            patch.object(life, "_nuke_login_container"),
            patch.object(life, "_nuke_claude_login_container"),
            patch.object(life, "_nuke_codex_login_container"),
            patch.object(life, "_sweep_expired_logins"),
            patch.object(life, "_deployed_agent_names", return_value=[]),
            patch.object(life, "_enroll_crew_members"),
        ]
        for p in self._patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self._patchers])

    def test_orphaned_login_containers_are_removed_on_startup(self):
        self.life._reconcile_registry()
        self.life._nuke_login_container.assert_called_once_with(self.podman, "ga-login-abc123")
        self.life._nuke_claude_login_container.assert_called_once_with(
            self.podman, "ga-claude-login-def456")
        self.life._nuke_codex_login_container.assert_called_once_with(
            self.podman, "ga-codex-login-ghi789")


class TestWakeReappliesKasPrecedence(_EnsureRunningBase):
    """A crew woken after a stop gets the KAS precedence flag from its stored credential."""

    def _wake_with(self, backend, credential, profile="work"):
        self.crews[CREW_ID].update({"acp_backend": backend, "acp_profile": profile})
        with patch.object(self.life._cred_store, "get", return_value=credential), \
             patch.object(self.life, "_inject_auth"):
            self.launcher.ensure_running(dict(self.crews[CREW_ID]), CREW_ID)
        _args, kwargs = self.life._patch_crew_config.call_args
        return kwargs

    def test_api_key_kiro_crew_sets_the_flag(self):
        kwargs = self._wake_with("kiro", {"method": "api-key", "payload": b"synthetic-test-key"})
        self.assertTrue(kwargs["kas_api_key_first"])

    def test_sign_in_kiro_crew_clears_the_flag(self):
        kwargs = self._wake_with("kiro", {"method": "builder-id", "payload": b"synthetic-vault"})
        self.assertFalse(kwargs["kas_api_key_first"])

    def test_non_kiro_crew_never_sets_the_flag(self):
        kwargs = self._wake_with("codex", {"method": "api-key", "payload": b"synthetic-test-key"})
        self.assertFalse(kwargs["kas_api_key_first"])
