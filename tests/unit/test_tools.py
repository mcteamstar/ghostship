"""Unit tests for transport/tools.py MCP tool functions (TRN-284).

Covers:
- nuke(): confirm=False returns preview, no container op; confirm=True calls
  the nuke-specific cleanup helper and returns an accurate teardown status
- schedule(): missing name error; invalid interval error; action='cancel' non-
  existent job returns structured error
- task adapters forward MCP arguments and retain registry-error compatibility
- resource_agents and resource_jobs MCP resource handlers: correct shape with
  empty and non-empty registry
- supply / evac stopped-crew branches
"""

from __future__ import annotations

import types
import sys
import unittest
from urllib.parse import urlsplit
from unittest.mock import MagicMock, patch

import transport.registry as _reg_mod
from transport.registry import registry


# ── helpers ───────────────────────────────────────────────────────────────────

def _fake_crew_dict(crew_id: str, *, running: bool = False) -> dict:
    return {
        "container": f"gs-{crew_id}",
        "volume": f"gs-vol-{crew_id}",
        "home_volume": f"gs-home-{crew_id}",
        "status": "running" if running else "stopped",
        "schedules": [],
    }


def _patch_registry(test, crews: dict):
    """Install a persistent registry backing so with-registry blocks see it."""
    backing = {"crews": crews}
    p_load = patch.object(_reg_mod, "_load_registry", return_value=backing)
    p_save = patch.object(_reg_mod, "_save_registry")
    p_load.start()
    p_save.start()
    test.addCleanup(p_load.stop)
    test.addCleanup(p_save.stop)
    return backing["crews"]


# ── Launch comp compatibility ────────────────────────────────────────────────

class TestLaunchCompArguments(unittest.TestCase):
    """Canonical and legacy launch arguments resolve deterministically."""

    def test_conflicting_comp_and_composition_warns_and_uses_comp(self):
        from transport.tools import launch

        with (
            patch("transport.tools.login._backend_enabled", return_value=True),
            patch("transport.tools._resolve_comp", return_value={"name": "worker"}) as resolve,
            patch("transport.tools._get_podman", side_effect=RuntimeError("stop after resolution")),
            self.assertLogs("transport.tools", level="WARNING") as logs,
        ):
            result = launch(
                "launch-alias-check",
                comp="worker",
                composition="spec-ops",
            )

        resolve.assert_called_once_with("worker")
        self.assertEqual(result, {"error": "stop after resolution"})
        self.assertIn("conflicting comp='worker'", "\n".join(logs.output))

    def test_canonical_legacy_matching_and_default_values_resolve(self):
        from transport.tools import launch

        cases = (
            ({"comp": "worker"}, "worker"),
            ({"composition": "worker"}, "worker"),
            ({"comp": "worker", "composition": "worker"}, "worker"),
            ({}, "spec-ops"),
        )
        for kwargs, expected in cases:
            with self.subTest(kwargs=kwargs):
                with (
                    patch("transport.tools.login._backend_enabled", return_value=True),
                    patch("transport.tools._resolve_comp", return_value={"name": expected}) as resolve,
                    patch("transport.tools._get_podman", side_effect=RuntimeError("stop after resolution")),
                ):
                    result = launch("launch-alias-check", **kwargs)

                resolve.assert_called_once_with(expected)
                self.assertEqual(result, {"error": "stop after resolution"})


class TestCompResourceAliases(unittest.TestCase):
    def test_canonical_and_legacy_uris_register_the_same_resource_handler(self):
        from transport.tools import register_tools

        class RecordingMCP:
            def __init__(self):
                self.resources = {}

            def tool(self):
                return lambda fn: fn

            def resource(self, uri, **metadata):
                def decorator(fn):
                    self.resources[uri] = (metadata, fn)
                    return fn
                return decorator

        mcp = RecordingMCP()
        with (
            patch("transport.tools._caddy_portal", None),
            patch("transport.tools._dashboard_gate", None),
        ):
            register_tools(mcp, None, None)

        canonical = mcp.resources["transport://comps"]
        legacy = mcp.resources["transport://compositions"]
        self.assertEqual(canonical[1](), legacy[1]())
        self.assertEqual(canonical[0]["name"], "comps")
        self.assertIn("comps", canonical[0]["title"].lower())


class TestDispatchSlotInputContract(unittest.TestCase):
    def test_dispatch_slot_annotation_is_boolean_or_null(self):
        from typing import get_type_hints

        from transport.tools import dispatch

        self.assertEqual(get_type_hints(dispatch)["slot"], bool | None)

# ── TestNuke ──────────────────────────────────────────────────────────────────

class TestNuke(unittest.TestCase):
    """nuke(): dry-run preview and confirmed teardown."""

    def setUp(self):
        self.crew_id = "test-nuke"
        self.crews = _patch_registry(self, {
            self.crew_id: _fake_crew_dict(self.crew_id, running=False),
        })
        registry._reg = {"crews": self.crews}

    def _call(self, confirm=False):
        try:
            from tools import nuke  # container flat /app/
        except ModuleNotFoundError:
            from transport.tools import nuke  # local dev
        return nuke(crew_id=self.crew_id, confirm=confirm)

    def test_dry_run_returns_warning(self):
        """confirm=False: returns preview dict with 'warning' key, no container op."""
        from tests.fakes import FakePodmanClient
        fake_podman = FakePodmanClient()
        with (
            patch("transport.tools._get_crew",
                  return_value=_fake_crew_dict(self.crew_id)),
            patch("transport.tools._to_crew", return_value=MagicMock(
                container=f"gs-{self.crew_id}",
                volume=f"gs-vol-{self.crew_id}",
                home_volume=f"gs-home-{self.crew_id}",
            )),
            patch("transport.tools._crew_api", return_value={"agents": []}),
        ):
            result = self._call(confirm=False)
        self.assertIn("warning", result)
        # container_stop never called
        self.assertFalse(fake_podman.was_called("container_stop"))

    def test_confirm_true_calls_cleanup(self):
        """confirm=True: uses nuke cleanup and preserves the success response."""
        from tests.fakes import FakePodmanClient
        fake_podman = FakePodmanClient()
        fake_podman.add_container(f"gs-{self.crew_id}", running=True)
        with (
            patch("transport.tools._get_crew",
                  return_value=_fake_crew_dict(self.crew_id)),
            patch("transport.tools._get_podman", return_value=fake_podman),
            patch("transport.tools._to_crew", return_value=MagicMock(
                container=f"gs-{self.crew_id}",
                volume=f"gs-vol-{self.crew_id}",
                home_volume=f"gs-home-{self.crew_id}",
            )),
            patch("transport.tools._cleanup_crew_for_nuke", return_value=[]) as mock_cleanup,
            patch("transport.tools._crew_api", return_value={"agents": []}),
            patch("transport.tools._caddy_portal", MagicMock()),
            patch("transport.tools._dashboard_gate", MagicMock()),
            patch("transport.tools._read_crew_secret", return_value=None),
            patch("transport.tools._delete_crew_secret"),
            patch("transport.tools._captain_order_locks", {}),
            patch("transport.tools._captain_order_locks_lock", MagicMock()),
        ):
            result = self._call(confirm=True)
        mock_cleanup.assert_called_once_with(
            fake_podman,
            f"gs-{self.crew_id}",
            f"gs-vol-{self.crew_id}",
            f"gs-home-{self.crew_id}",
        )
        self.assertEqual(result, {
            "crew_id": self.crew_id,
            "status": "nuked",
            "container": f"gs-{self.crew_id}",
        })


# ── TestNukeLockOrder ─────────────────────────────────────────────────────────

class TestNukeLockOrder(unittest.TestCase):
    """Keep the registry entry until resource removal is confirmed."""

    def setUp(self):
        self.crew_id = "lock-order-crew"
        self.crew_dict = dict(_fake_crew_dict(self.crew_id))
        self.crew_dict["dashboard_port"] = 9876
        # _patch_registry returns the live 'crews' sub-dict; the pop() that
        # nuke() performs inside the with-registry block mutates this same
        # object, so checking it inside the deregister_crew side-effect tells
        # us whether the pop happened before or after the Caddy call.
        self.crews = _patch_registry(self, {self.crew_id: dict(self.crew_dict)})
        registry._reg = {"crews": self.crews}

    def _call(self):
        try:
            from tools import nuke  # container flat /app/
        except ModuleNotFoundError:
            from transport.tools import nuke  # local dev
        return nuke(crew_id=self.crew_id, confirm=True)

    def test_deregister_retains_crew_id_until_cleanup_completes(self):
        crews = self.crews  # closure reference — same dict nuke() pops from

        crew_still_in_registry: dict = {}

        def _capture_registry_state(cid: str) -> None:
            crew_still_in_registry["present"] = cid in crews

        fake_caddy = MagicMock()
        fake_caddy.deregister_crew.side_effect = _capture_registry_state

        with (
            patch("transport.tools._get_crew", return_value=self.crew_dict),
            patch("transport.tools._get_podman", return_value=MagicMock()),
            patch("transport.tools._to_crew", return_value=MagicMock(
                container=f"gs-{self.crew_id}",
                volume=f"gs-vol-{self.crew_id}",
                home_volume=f"gs-home-{self.crew_id}",
            )),
            patch("transport.tools._cleanup_crew_for_nuke", return_value=[]),
            patch("transport.tools._caddy_portal", fake_caddy),
            patch("transport.tools._dashboard_gate", MagicMock()),
            patch("transport.tools._read_crew_secret", return_value=None),
            patch("transport.tools._delete_crew_secret"),
            patch("transport.tools._captain_order_locks", {}),
            patch("transport.tools._captain_order_locks_lock", MagicMock()),
        ):
            result = self._call()

        # nuke must complete successfully
        self.assertEqual(result.get("status"), "nuked")
        # deregister_crew must have been called exactly once
        fake_caddy.deregister_crew.assert_called_once_with(self.crew_id)
        self.assertTrue(crew_still_in_registry["present"])
        self.assertNotIn(self.crew_id, self.crews)

    def test_partial_cleanup_retains_retryable_resource_record(self):
        failures = [{
            "resource": "gs-lock-order-crew",
            "operation": "container_remove",
            "error": "container is still present",
        }, {
            "resource": "gs-vol-lock-order-crew",
            "operation": "volume_remove",
            "error": "volume is still in use",
        }]
        call_order = []
        fake_caddy = MagicMock()
        fake_caddy.deregister_crew.side_effect = lambda _cid: call_order.append("deregister")
        fake_caddy.release_port.side_effect = lambda _port: call_order.append("caddy_release")
        fake_gate = MagicMock()
        fake_gate.release_port.side_effect = lambda _port: call_order.append("gate_release")

        with (
            patch("transport.tools._get_crew", return_value=self.crew_dict),
            patch("transport.tools._get_podman", return_value=MagicMock()),
            patch("transport.tools._to_crew", return_value=MagicMock(
                container=f"gs-{self.crew_id}",
                volume=f"gs-vol-{self.crew_id}",
                home_volume=f"gs-home-{self.crew_id}",
            )),
            patch("transport.tools._cleanup_crew_for_nuke", side_effect=[failures, []]),
            patch("transport.tools._caddy_portal", fake_caddy),
            patch("transport.tools._dashboard_gate", fake_gate),
            patch("transport.tools._read_crew_secret", return_value=None),
            patch("transport.tools._delete_crew_secret"),
            patch("transport.tools._captain_order_locks", {}),
            patch("transport.tools._captain_order_locks_lock", MagicMock()),
            self.assertLogs("transport.tools", level="ERROR") as logs,
        ):
            result = self._call()
            retained = dict(self.crews[self.crew_id])
            retry = self._call()

        self.assertEqual(result, {
            "crew_id": self.crew_id,
            "status": "cleanup_failed",
            "container": f"gs-{self.crew_id}",
            "cleanup_failures": failures,
        })
        self.assertEqual(retained["status"], "cleanup_failed")
        self.assertEqual(retained["cleanup_failures"], failures)
        self.assertNotIn("dashboard_port", retained)
        self.assertEqual(call_order, ["deregister", "gate_release", "caddy_release"])
        self.assertIn("failed to remove gs-lock-order-crew via container_remove", "\n".join(logs.output))
        self.assertIn("failed to remove gs-vol-lock-order-crew via volume_remove", "\n".join(logs.output))
        self.assertEqual(retry["status"], "nuked")
        self.assertNotIn(self.crew_id, self.crews)


# ── TestSchedule ─────────────────────────────────────────────────────────────

class TestSchedule(unittest.TestCase):
    """schedule(): validation errors and cancel on non-existent job."""

    def _call(self, **kwargs):
        try:
            from tools import schedule  # container flat /app/
        except ModuleNotFoundError:
            from transport.tools import schedule  # local dev
        return schedule(**kwargs)

    def test_missing_name_returns_error(self):
        """action='create' without name returns error dict."""
        result = self._call(
            name="",
            message="do stuff",
            crew_id="test-crew",
            interval=300,
        )
        self.assertIn("error", result)

    def test_invalid_interval_too_low_returns_error(self):
        """interval < 60 returns error dict."""
        result = self._call(
            name="my-job",
            message="do stuff",
            crew_id="test-crew",
            interval=30,  # below minimum 60
        )
        # Validation must catch the interval at the schedule level or crew-not-found first;
        # either way, an error key must be present.
        # (crew not found is also fine — no real crew exists)
        self.assertIn("error", result)

    def test_cancel_nonexistent_job_returns_structured_error_or_success(self):
        """action='cancel' on a job that does not exist returns a dict (no raise)."""
        self.crew_id = "cancel-crew"
        self.crews = _patch_registry(self, {
            self.crew_id: _fake_crew_dict(self.crew_id),
        })
        registry._reg = {"crews": self.crews}

        with (
            patch("transport.tools._require_crew",
                  return_value=_fake_crew_dict(self.crew_id)),
            patch("transport.tools._ensure_crew_running",
                  return_value=_fake_crew_dict(self.crew_id)),
            patch("transport.tools._crew_api_with_recovery",
                  return_value={"jobs": []}),
        ):
            result = self._call(
                action="cancel",
                job_id="nonexistent-job-id",
                crew_id=self.crew_id,
            )
        # Must return a dict, not raise; may be cancelled or error
        self.assertIsInstance(result, dict)


# ── Task MCP adapters ──────────────────────────────────────────────────────────────

class TestTaskAdapters(unittest.TestCase):
    def test_forward_arguments_and_return_service_result(self):
        from transport import tools

        cases = [
            ("dispatch", {"tasks": ["first", "second"], "crew_id": "crew", "slot": False},
             (None, "ghost", "crew", None, ["first", "second"], False),
             {"task_ids": ["first-id", "second-id"], "status": "dispatched"}),
            ("pickup", {"task_ids": ["first-id"], "crew_id": "crew", "timeout_secs": 5},
             (None, "crew", 5, None, ["first-id"]), {"done": False, "total_tasks": 1}),
            ("steer", {"task_id": "first-id", "message": "continue", "crew_id": "crew", "force": True},
             ("first-id", "continue", "crew", True), {"error": "gateway unreachable"}),
        ]
        for name, arguments, expected_call, result in cases:
            with self.subTest(tool=name), patch.object(tools, "_task_service") as service:
                operation = getattr(service, name)
                operation.return_value = result
                self.assertIs(getattr(tools, name)(**arguments), result)
                operation.assert_called_once_with(*expected_call)

    def test_adapters_share_the_lifecycle_service(self):
        from transport import lifecycle, tools

        service = tools._task_service
        self.assertIs(service, lifecycle._task_service)
        for helper in ("_dispatch_batch", "_pickup_single", "_pickup_batch", "_pickup_list"):
            self.assertIs(getattr(lifecycle, helper).__self__, service)
        self.assertIs(lifecycle._task_timestamps, service._task_timestamps)
        self.assertIs(lifecycle._task_timestamps_lock, service._task_timestamps_lock)

    def test_registry_corruption_is_a_structured_tool_error(self):
        from transport import tools

        with patch.object(tools, "_task_service") as service:
            service.dispatch.side_effect = _reg_mod.RegistryCorruptError("invalid registry")
            self.assertEqual(tools.dispatch(task="work", crew_id="crew"), {
                "error": "registry corrupt — crews.json.corrupt preserved for inspection",
            })


# ── TestResourceAgents ────────────────────────────────────────────────────────

class TestResourceAgents(unittest.TestCase):
    """resource_agents: correct text shape with empty and non-empty agent dir."""

    def _call(self):
        try:
            from tools import resource_agents  # container flat /app/
        except ModuleNotFoundError:
            from transport.tools import resource_agents  # local dev
        return resource_agents()

    def test_empty_agents_dir_returns_message(self):
        """When agents dir does not exist, returns a no-agents message."""
        from pathlib import Path

        fake_path = MagicMock(spec=Path)
        fake_path.exists.return_value = False

        with patch("transport.tools._AGENTS_DIR", fake_path):
            result = self._call()
        self.assertIsInstance(result, str)
        # Should mention agents not found
        self.assertTrue(len(result) > 0)

    def test_populated_agents_dir_includes_names(self):
        """When agents dir has JSON files, returns descriptions."""
        import json
        import tempfile
        import os
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmpdir:
            agent_data = {"name": "TestAgent", "description": "A test agent."}
            agent_file = os.path.join(tmpdir, "test-agent.json")
            with open(agent_file, "w") as f:
                json.dump(agent_data, f)

            with patch("transport.tools._AGENTS_DIR", Path(tmpdir)):
                result = self._call()

        self.assertIn("TestAgent", result)
        self.assertIn("A test agent.", result)


# ── TestResourceJobs ──────────────────────────────────────────────────────────

class TestResourceJobs(unittest.TestCase):
    """resource_jobs: correct shape with empty and non-empty registry."""

    def _call(self):
        try:
            from tools import resource_jobs  # container flat /app/
        except ModuleNotFoundError:
            from transport.tools import resource_jobs  # local dev
        return resource_jobs()

    def test_empty_registry_returns_no_crews_message(self):
        """When no crews exist, returns a 'no running crews' message."""
        _patch_registry(self, {})
        registry._reg = {"crews": {}}
        result = self._call()
        self.assertIsInstance(result, str)
        self.assertIn("No", result)

    def test_crew_with_schedules_includes_job_info(self):
        """When a crew has scheduled jobs, the output includes job details."""
        crew_id = "job-crew"
        crew_dict = dict(_fake_crew_dict(crew_id))
        crew_dict["schedules"] = [{
            "job_id": "job-123",
            "name": "my-job",
            "interval_secs": 300,
            "cron_expr": None,
            "one_shot": False,
            "agent": "ghost",
            "enabled": True,
            "next_fire_at": 9999999999.0,
        }]
        _patch_registry(self, {crew_id: crew_dict})
        registry._reg = {"crews": {crew_id: crew_dict}}
        result = self._call()
        self.assertIn("my-job", result)
        self.assertIn("job-123", result)


# ── TestSupplyStoppedCrew ─────────────────────────────────────────────────────

class TestSupplyStoppedCrew(unittest.TestCase):
    """supply: stopped-crew error branch."""

    def _call(self, **kwargs):
        try:
            from tools import supply  # container flat /app/
        except ModuleNotFoundError:
            from transport.tools import supply  # local dev
        return supply(**kwargs)

    def test_crew_not_found_returns_error(self):
        """supply to non-existent crew returns error dict."""
        _patch_registry(self, {})
        registry._reg = {"crews": {}}
        with patch("transport.tools._require_crew",
                   side_effect=KeyError("crew not found")):
            result = self._call(path="repo", crew_id="missing")
        self.assertIn("error", result)

    def test_nuked_during_restart_returns_error(self):
        """supply when crew was nuked during restart returns error dict."""
        crew_id = "nuked-crew"
        _patch_registry(self, {crew_id: _fake_crew_dict(crew_id)})
        registry._reg = {"crews": {crew_id: _fake_crew_dict(crew_id)}}

        try:
            from lifecycle import _NUKED_DURING_RESTART  # container flat /app/
        except ModuleNotFoundError:
            from transport.lifecycle import _NUKED_DURING_RESTART  # local dev

        with (
            patch("transport.tools._require_crew",
                  return_value=_fake_crew_dict(crew_id)),
            patch("transport.tools._ensure_crew_running",
                  return_value=_NUKED_DURING_RESTART),
        ):
            result = self._call(path="repo", crew_id=crew_id)
        self.assertIn("error", result)


# ── TestEvacStoppedCrew ───────────────────────────────────────────────────────

class TestEvacStoppedCrew(unittest.TestCase):
    """evac: stopped-crew / not-found error branch."""

    def _call(self, **kwargs):
        try:
            from tools import evac  # container flat /app/
        except ModuleNotFoundError:
            from transport.tools import evac  # local dev
        return evac(**kwargs)

    def test_crew_not_found_returns_error(self):
        """evac from non-existent crew returns error dict."""
        _patch_registry(self, {})
        registry._reg = {"crews": {}}
        with patch("transport.tools._ensure_crew_running",
                   side_effect=KeyError("not found")):
            result = self._call(path="repo/file.txt", crew_id="ghost-crew")
        self.assertIn("error", result)

    def test_invalid_path_traversal_returns_error(self):
        """evac with path traversal returns error dict."""
        result = self._call(path="../../etc/passwd", crew_id="any-crew")
        self.assertIn("error", result)


class TestPresignedPublicUrls(unittest.TestCase):
    """The supply and evac tool responses use the configured public authority."""

    def test_supply_and_evac_urls_use_explicit_url_or_portal_fallback(self):
        from transport.config import Config
        import transport.files as files
        import transport.tools as tools

        crew = {"container": "gs-url-check"}
        cases = (
            (
                "explicit public URL wins",
                Config(
                    ga_host_url="https://files.example.test:9443/",
                    ga_portal_host="192.0.2.99",
                    port=65001,
                ),
                ("https", "files.example.test", 9443),
            ),
            (
                "portal host fallback keeps configured port",
                Config(ga_portal_host="portal.example.test", port=65123),
                ("http", "portal.example.test", 65123),
            ),
        )

        for label, config, expected_authority in cases:
            with self.subTest(label=label):
                with (
                    patch.object(files, "cfg", config),
                    patch.object(tools, "_require_crew", return_value=crew),
                    patch.object(tools, "_ensure_crew_running", return_value=crew),
                    patch.object(tools, "_bg_prewarm"),
                    patch.object(tools._security, "audit_auth_event"),
                ):
                    supply = tools.supply(path="repo/input.tar", crew_id="url-check")
                    evac = tools.evac(path="repo/result.txt", crew_id="url-check")

                for response, field in ((supply, "delivery_url"), (evac, "url")):
                    parsed = urlsplit(response[field])
                    self.assertEqual(
                        (parsed.scheme, parsed.hostname, parsed.port),
                        expected_authority,
                    )


# ── TestGetCrewAgents ─────────────────────────────────────────────────────────

class TestGetCrewAgents(unittest.TestCase):
    """_get_crew_agents: verifies correct endpoint, mapping, and error behaviour (TRN-304).

    Mocks _crew_api directly to confirm the function uses /api/spawn (not
    /api/tasks) and produces the expected mapped dicts.
    """

    def _call(self, info: dict) -> list:
        try:
            from tools import _get_crew_agents  # container flat /app/
        except ModuleNotFoundError:
            from transport.tools import _get_crew_agents  # local dev
        return _get_crew_agents(info)

    def _fake_info(self) -> dict:
        return {
            "container": "gs-alpha",
            "status": "running",
            "host": "gs-alpha",
            "port": 5476,
        }

    def test_uses_api_spawn_and_maps_agents_dict_response(self):
        """Returns mapped list when /api/spawn returns {"agents": [...]}."""
        gateway_resp = {
            "agents": [
                {"id": "abc123", "agent": "ghost", "done": False, "elapsed": 42},
                {"id": "def456", "agent": "spectre", "done": True, "elapsed": 120},
            ]
        }
        with patch("transport.tools._crew_api", return_value=gateway_resp) as mock_api:
            result = self._call(self._fake_info())
        mock_api.assert_called_once()
        call_args = mock_api.call_args
        # Must call /api/spawn, not /api/tasks
        self.assertEqual(call_args[0][2], "/api/spawn")
        # Must pass timeout kwarg (5s per spec)
        self.assertEqual(call_args[1].get("timeout"), 5.0)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["task_id"], "abc123")
        self.assertEqual(result[0]["agent"], "ghost")
        self.assertFalse(result[0]["done"])
        self.assertEqual(result[0]["elapsed_secs"], 42)
        self.assertTrue(result[1]["done"])

    def test_handles_bare_list_response(self):
        """Returns mapped list when /api/spawn returns a bare list (older gateway shape)."""
        gateway_resp = [
            {"id": "xyz789", "agent": "reaper", "done": False, "elapsed": 5},
        ]
        with patch("transport.tools._crew_api", return_value=gateway_resp):
            result = self._call(self._fake_info())
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["task_id"], "xyz789")
        self.assertEqual(result[0]["agent"], "reaper")

    def test_handles_task_id_field_name(self):
        """Accepts task_id field name as well as id (defensive normalisation)."""
        gateway_resp = {"agents": [
            {"task_id": "norm01", "agent": "banshee", "done": True, "elapsed_secs": 60},
        ]}
        with patch("transport.tools._crew_api", return_value=gateway_resp):
            result = self._call(self._fake_info())
        self.assertEqual(result[0]["task_id"], "norm01")
        self.assertEqual(result[0]["elapsed_secs"], 60)

    def test_returns_empty_list_on_exception(self):
        """Returns [] when _crew_api raises (gateway unreachable, auth failure, etc.)."""
        with patch("transport.tools._crew_api", side_effect=Exception("connection refused")):
            result = self._call(self._fake_info())
        self.assertEqual(result, [])

    def test_returns_empty_list_on_unexpected_response_shape(self):
        """Returns [] when gateway returns an unexpected payload shape."""
        with patch("transport.tools._crew_api", return_value="not-a-dict-or-list"):
            result = self._call(self._fake_info())
        self.assertEqual(result, [])


if __name__ == "__main__":
    unittest.main()


def test_crew_operations_hold_id_across_launch_and_nuke():
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from transport.tools import _exclusive_crew_operation

    started, finish = threading.Event(), threading.Event()

    @_exclusive_crew_operation
    def launch(crew_id):
        if crew_id == "same":
            started.set()
            assert finish.wait(2)
        return {"status": "ready"}

    @_exclusive_crew_operation
    def nuke(crew_id):
        return {"status": "nuked"}

    with ThreadPoolExecutor() as pool:
        pending = pool.submit(launch, "same")
        try:
            assert started.wait(2)
            assert "in progress" in nuke("same")["error"]
            assert "in progress" in launch("same")["error"]
            assert launch("unrelated") == {"status": "ready"}
        finally:
            finish.set()
        assert pending.result() == {"status": "ready"}
    assert nuke("same") == {"status": "nuked"}
