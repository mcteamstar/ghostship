"""Unit tests for TRN-286 Radar changes.

Covers:
  - _build_crews_payload: empty fleet, running crew, stopped crew, crew with
    dashboard_url.
  - _handle_internal_crews_get: 200 JSON, correct Content-Type, correct shape
    when fleet is empty or has one crew.
"""

from __future__ import annotations

import asyncio
import json
import unittest
from unittest.mock import patch

import httpx2 as httpx

from tests.fakes import FakePodmanClient


# ── helpers ───────────────────────────────────────────────────────────────────

def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


def _make_scope(method: str, path: str) -> dict:
    return {
        "type": "http",
        "method": method.upper(),
        "path": path,
        "query_string": b"",
        "headers": [],
    }


async def _receive():
    return {"type": "http.request", "body": b"", "more_body": False}


def _collect_send():
    messages: list[dict] = []

    async def _send(message):
        messages.append(message)

    return messages, _send


def _status_of(messages):
    for m in messages:
        if m.get("type") == "http.response.start":
            return m["status"]
    return None


def _headers_of(messages) -> dict[str, str]:
    for m in messages:
        if m.get("type") == "http.response.start":
            return {
                k.decode().lower(): v.decode()
                for k, v in m.get("headers", [])
            }
    return {}


def _body_of(messages) -> bytes:
    parts = [m.get("body", b"") for m in messages if m.get("type") == "http.response.body"]
    return b"".join(parts)


# ── import helpers ────────────────────────────────────────────────────────────

def _import_build_internal_fleet_payload():
    try:
        from tools import _build_internal_fleet_payload  # container: flat /app/
    except ModuleNotFoundError:
        from transport.tools import _build_internal_fleet_payload  # local dev
    return _build_internal_fleet_payload


def _import_build_crews_payload():
    try:
        from tools import _build_crews_payload  # container: flat /app/
    except ModuleNotFoundError:
        from transport.tools import _build_crews_payload  # local dev
    return _build_crews_payload


def _import_registry_module():
    try:
        import registry as _reg_mod
    except ModuleNotFoundError:
        from transport import registry as _reg_mod
    return _reg_mod


def _import_server():
    try:
        import server as _s
    except ModuleNotFoundError:
        from transport import server as _s
    return _s


# ── _build_crews_payload tests ────────────────────────────────────────────────

class TestBuildCrewsPayloadEmptyFleet(unittest.TestCase):
    """_build_crews_payload returns a valid payload for an empty registry."""

    def _run_with_empty_registry(self) -> dict:
        _build_crews_payload = _import_build_crews_payload()
        _reg_mod = _import_registry_module()
        podman = FakePodmanClient()
        with patch.object(_reg_mod, "_load_registry", return_value={"crews": {}}):
            return _build_crews_payload(podman)

    def test_crews_list_is_empty(self):
        result = self._run_with_empty_registry()
        self.assertEqual(result["crews"], [])

    def test_active_crews_is_zero(self):
        result = self._run_with_empty_registry()
        self.assertEqual(result["active_crews"], 0)

    def test_max_active_crews_present(self):
        result = self._run_with_empty_registry()
        self.assertIn("max_active_crews", result)

    def test_host_memory_present(self):
        # FakePodmanClient returns a valid system_info, so host_memory_available_gb
        # should be a number (not None).
        result = self._run_with_empty_registry()
        self.assertIn("host_memory_available_gb", result)

    def test_no_podman_still_returns_valid_shape(self):
        _build_crews_payload = _import_build_crews_payload()
        _reg_mod = _import_registry_module()
        with patch.object(_reg_mod, "_load_registry", return_value={"crews": {}}):
            result = _build_crews_payload(None)
        self.assertEqual(result["crews"], [])
        self.assertIsNone(result["host_memory_available_gb"])


class TestBuildCrewsPayloadRunningCrew(unittest.TestCase):
    """_build_crews_payload with a single running crew."""

    def setUp(self):
        self._build_crews_payload = _import_build_crews_payload()
        self._reg_mod = _import_registry_module()
        self._container_name = "ga-crew-alpha"
        self._podman = FakePodmanClient()
        self._podman.add_container(
            self._container_name,
            running=True,
            inspect={
                "Name": self._container_name,
                "State": {
                    "Status": "running",
                    "StartedAt": "2026-01-01T00:00:00Z",
                },
            },
        )
        self._registry_data = {
            "crews": {
                "alpha": {
                    "container": self._container_name,
                    "status": "running",
                    "composition": "spec-ops",
                    "acp_backend": "kiro",
                    "created_at": "2026-01-01T00:00:00Z",
                    "last_task_at": None,
                }
            }
        }

    def _call(self) -> dict:
        from transport import lifecycle
        from transport.crew_gateway import CrewGatewayClient

        with httpx.Client(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, request=request, json={"status": "ok"})
            )
        ) as http:
            gateway = CrewGatewayClient(
                http,
                refresh_cookie=lambda *_: False,
                restore_crew=lambda crew, *_: crew,
                removed_crew=object(),
            )
            with patch.object(self._reg_mod, "_load_registry", return_value=self._registry_data), \
                 patch.object(lifecycle, "_gateway_client", gateway):
                return self._build_crews_payload(self._podman)

    def test_returns_one_crew(self):
        result = self._call()
        self.assertEqual(len(result["crews"]), 1)

    def test_crew_id(self):
        result = self._call()
        self.assertEqual(result["crews"][0]["crew_id"], "alpha")

    def test_status_is_running(self):
        result = self._call()
        self.assertEqual(result["crews"][0]["status"], "running")

    def test_active_crews_count(self):
        result = self._call()
        self.assertEqual(result["active_crews"], 1)

    def test_uptime_secs_present(self):
        result = self._call()
        self.assertIsNotNone(result["crews"][0]["uptime_secs"])

    def test_dashboard_url_none_when_no_port(self):
        result = self._call()
        self.assertIsNone(result["crews"][0]["dashboard_url"])


class TestBuildCrewsPayloadStoppedCrew(unittest.TestCase):
    """_build_crews_payload with a single stopped crew."""

    def setUp(self):
        self._build_crews_payload = _import_build_crews_payload()
        self._reg_mod = _import_registry_module()
        self._podman = FakePodmanClient()
        self._registry_data = {
            "crews": {
                "beta": {
                    "container": "ga-crew-beta",
                    "status": "stopped",
                    "composition": "kirocrew",
                    "acp_backend": "kiro",
                    "created_at": "2026-01-01T00:00:00Z",
                    "last_task_at": None,
                }
            }
        }

    def _call(self) -> dict:
        with patch.object(self._reg_mod, "_load_registry", return_value=self._registry_data):
            return self._build_crews_payload(self._podman)

    def test_status_is_stopped(self):
        result = self._call()
        self.assertEqual(result["crews"][0]["status"], "stopped")

    def test_gateway_healthy_false(self):
        result = self._call()
        self.assertFalse(result["crews"][0]["gateway_healthy"])

    def test_active_crews_zero(self):
        result = self._call()
        self.assertEqual(result["active_crews"], 0)

    def test_uptime_secs_none(self):
        result = self._call()
        self.assertIsNone(result["crews"][0]["uptime_secs"])


class TestBuildCrewsPayloadDashboardUrl(unittest.TestCase):
    """_build_crews_payload populates dashboard_url when dashboard_port is set."""

    def setUp(self):
        self._build_crews_payload = _import_build_crews_payload()
        self._reg_mod = _import_registry_module()
        self._podman = FakePodmanClient()
        self._registry_data = {
            "crews": {
                "gamma": {
                    "container": "ga-crew-gamma",
                    "status": "stopped",
                    "composition": "kirocrew",
                    "acp_backend": "kiro",
                    "created_at": "2026-01-01T00:00:00Z",
                    "last_task_at": None,
                    "dashboard_port": 62000,
                }
            }
        }

    def _call(self) -> dict:
        with patch.object(self._reg_mod, "_load_registry", return_value=self._registry_data):
            return self._build_crews_payload(self._podman)

    def test_dashboard_url_not_none(self):
        result = self._call()
        self.assertIsNotNone(result["crews"][0]["dashboard_url"])

    def test_dashboard_url_contains_port(self):
        result = self._call()
        url = result["crews"][0]["dashboard_url"]
        self.assertIn("62000", url)


class TestFleetCompCompatibility(unittest.TestCase):
    def _build_payloads(self, info: dict) -> tuple[dict, dict]:
        _build_crews_payload = _import_build_crews_payload()
        _build_internal_fleet_payload = _import_build_internal_fleet_payload()
        _reg_mod = _import_registry_module()
        registry_data = {"crews": {"alpha": {"container": "gs-alpha", "status": "stopped", **info}}}
        with patch.object(_reg_mod, "_load_registry", return_value=registry_data):
            mcp_payload = _build_crews_payload(None)
            rest_payload = _build_internal_fleet_payload(None)
        return mcp_payload["crews"][0], rest_payload["crews"][0]

    def test_legacy_only_field_is_returned_as_equal_aliases(self):
        mcp_crew, rest_crew = self._build_payloads({"composition": "worker"})

        for crew in (mcp_crew, rest_crew):
            self.assertEqual(crew["comp"], "worker")
            self.assertEqual(crew["composition"], "worker")
        self.assertEqual(mcp_crew["comp"], rest_crew["comp"])
        self.assertEqual(mcp_crew["composition"], rest_crew["composition"])

    def test_conflicting_persisted_fields_warn_and_normalize_to_comp(self):
        from transport import crew as crew_mod

        crew_mod._warned_comp_conflicts.clear()
        with self.assertLogs("transport.crew", level="WARNING") as captured:
            mcp_crew, rest_crew = self._build_payloads(
                {"comp": "spec-ops", "composition": "worker"}
            )

        self.assertEqual(mcp_crew["comp"], "spec-ops")
        self.assertEqual(mcp_crew["composition"], "spec-ops")
        self.assertEqual(rest_crew["comp"], "spec-ops")
        self.assertEqual(rest_crew["composition"], "spec-ops")
        # Both payload builders read the record, but the conflict is logged once.
        self.assertEqual(len(captured.records), 1)

    def test_record_without_comp_fields_uses_spec_ops_default(self):
        mcp_crew, rest_crew = self._build_payloads({})

        for crew in (mcp_crew, rest_crew):
            self.assertEqual(crew["comp"], "spec-ops")
            self.assertEqual(crew["composition"], "spec-ops")


# ── _handle_internal_crews_get tests ─────────────────────────────────────────

class TestHandleInternalCrewsGet(unittest.TestCase):
    """GET /internal/crews returns fleet payload with valid X-Transport-Token,
    and 401 when the token is missing or wrong (enforced by TransportSecretMiddleware
    which wraps the whole app — these tests call the handler directly so they
    only verify the payload shape)."""

    def _run_handler(self, registry_data: dict) -> tuple[list[dict], bytes]:
        _s = _import_server()
        _reg_mod = _import_registry_module()
        handler = _s._handle_internal_crews_get
        scope = _make_scope("GET", "/internal/crews")
        messages, send = _collect_send()

        async def _invoke():
            from starlette.requests import Request
            req = Request(scope, _receive)
            resp = await handler(req)
            await resp(scope, _receive, send)

        with patch.object(_reg_mod, "_load_registry", return_value=registry_data), \
             patch("transport.tools._get_podman", side_effect=RuntimeError("no podman in test")):
            _run(_invoke())
        return messages, _body_of(messages)

    def test_status_200_empty_fleet(self):
        messages, _ = self._run_handler({"crews": {}})
        self.assertEqual(_status_of(messages), 200)

    def test_content_type_json(self):
        messages, _ = self._run_handler({"crews": {}})
        ct = _headers_of(messages).get("content-type", "")
        self.assertIn("application/json", ct)

    def test_empty_fleet_shape(self):
        _, body = self._run_handler({"crews": {}})
        data = json.loads(body)
        self.assertIn("crews", data)
        self.assertIn("active_crews", data)
        self.assertIn("max_active_crews", data)
        self.assertEqual(data["crews"], [])

    def test_fleet_one_crew(self):
        registry_data = {
            "crews": {
                "delta": {
                    "container": "ga-crew-delta",
                    "status": "stopped",
                    "composition": "kirocrew",
                    "acp_backend": "kiro",
                    "created_at": "2026-01-01T00:00:00Z",
                    "last_task_at": None,
                }
            }
        }
        _, body = self._run_handler(registry_data)
        data = json.loads(body)
        self.assertEqual(len(data["crews"]), 1)
        self.assertEqual(data["crews"][0]["crew_id"], "delta")


class TestInternalCrewsLastCheckinAt(unittest.TestCase):
    """GET /internal/crews returns captain.last_checkin_at from registry."""

    def _run_internal_handler(self, registry_data: dict) -> dict:
        _build_internal_fleet_payload = _import_build_internal_fleet_payload()
        _reg_mod = _import_registry_module()
        podman = FakePodmanClient()
        with patch.object(_reg_mod, "_load_registry", return_value=registry_data), \
             patch("transport.lifecycle._probe_gateway", return_value=False):
            return _build_internal_fleet_payload(podman)

    def test_internal_crews_includes_last_checkin_at(self):
        """captain.last_checkin_at is present and matches the registry value."""
        checkin_ts = "2026-10-30T06:00:00+00:00"
        registry_data = {
            "crews": {
                "echo": {
                    "container": "ga-crew-echo",
                    "status": "stopped",
                    "composition": "kirocrew",
                    "acp_backend": "kiro",
                    "created_at": "2026-01-01T00:00:00Z",
                    "last_task_at": None,
                    "schedules": [
                        {
                            "type": "captain",
                            "enabled": True,
                            "interval_secs": 300,
                            "last_checkin_at": checkin_ts,
                        }
                    ],
                }
            }
        }
        result = self._run_internal_handler(registry_data)
        self.assertEqual(len(result["crews"]), 1)
        crew = result["crews"][0]
        self.assertIsNotNone(crew["captain"])
        self.assertIn("last_checkin_at", crew["captain"])
        self.assertEqual(crew["captain"]["last_checkin_at"], checkin_ts)

    def test_internal_crews_agents_always_empty(self):
        """agents is [] for the internal endpoint even if the crew has tasks.

        No _crew_api mock is needed — the internal builder never calls it.
        """
        registry_data = {
            "crews": {
                "foxtrot": {
                    "container": "ga-crew-foxtrot",
                    "status": "stopped",
                    "composition": "kirocrew",
                    "acp_backend": "kiro",
                    "created_at": "2026-01-01T00:00:00Z",
                    "last_task_at": None,
                    # No schedules key at all — captain should be None
                }
            }
        }
        # Intentionally no patch for _crew_api — the internal builder must not
        # call it; if it did, the test would fail with an AttributeError.
        result = self._run_internal_handler(registry_data)
        self.assertEqual(len(result["crews"]), 1)
        crew = result["crews"][0]
        self.assertEqual(crew["agents"], [])
        self.assertIsNone(crew["captain"])


class TestHandleInternalCrewAgentsGet(unittest.TestCase):
    """GET /internal/crews/{crew_id}/agents — TRN-304.

    Tests call the handler directly (bypass middleware auth) to verify payload
    shape and status codes.
    """

    def _run_handler(self, crew_id: str, registry_info, gateway_tasks=None):
        _s = _import_server()
        _reg_mod = _import_registry_module()

        path = f"/internal/crews/{crew_id}/agents"
        scope = _make_scope("GET", path)
        messages, send = _collect_send()

        def _fake_get_crew(cid):
            if registry_info is None:
                raise KeyError(f"crew '{cid}' not found")
            return registry_info

        def _fake_get_crew_agents(info):
            return gateway_tasks if gateway_tasks is not None else []

        async def _invoke():
            from starlette.requests import Request
            req = Request(scope, _receive)
            resp = await _s._handle_internal_crew_agents_get(req)
            await resp(scope, _receive, send)

        with patch("transport.server._get_crew", side_effect=_fake_get_crew), \
             patch("transport.tools._get_crew_agents", side_effect=_fake_get_crew_agents):
            _run(_invoke())
        return messages, _body_of(messages)

    def test_unknown_crew_returns_404(self):
        messages, body = self._run_handler("no-such-crew", None)
        self.assertEqual(_status_of(messages), 404)
        data = json.loads(body)
        self.assertIn("error", data)

    def test_stopped_crew_returns_empty_agents(self):
        info = {
            "container": "ga-crew-stopped",
            "status": "stopped",
            "composition": "kirocrew",
        }
        messages, body = self._run_handler("stopped-crew", info)
        self.assertEqual(_status_of(messages), 200)
        data = json.loads(body)
        self.assertEqual(data, {"agents": []})

    def test_running_crew_returns_mapped_task_list(self):
        info = {
            "container": "ga-crew-alpha",
            "status": "running",
            "composition": "kirocrew",
            "host": "gs-alpha",
            "port": 5476,
        }
        gateway_tasks = [
            {"task_id": "abc123", "agent": "ghost", "done": False, "elapsed_secs": 42},
            {"task_id": "def456", "agent": "spectre", "done": True, "elapsed_secs": 120},
        ]
        messages, body = self._run_handler("alpha", info, gateway_tasks)
        self.assertEqual(_status_of(messages), 200)
        data = json.loads(body)
        self.assertIn("agents", data)
        self.assertEqual(len(data["agents"]), 2)
        self.assertEqual(data["agents"][0]["task_id"], "abc123")
        self.assertEqual(data["agents"][0]["agent"], "ghost")
        self.assertFalse(data["agents"][0]["done"])
        self.assertTrue(data["agents"][1]["done"])

    def test_gateway_error_returns_empty_agents(self):
        info = {
            "container": "ga-crew-beta",
            "status": "running",
            "composition": "kirocrew",
        }
        # _get_crew_agents returns [] (e.g. gateway unreachable)
        messages, body = self._run_handler("beta", info, [])
        self.assertEqual(_status_of(messages), 200)
        data = json.loads(body)
        self.assertEqual(data, {"agents": []})


if __name__ == "__main__":
    unittest.main()


class TestHandleInternalCrewBotsGet(unittest.TestCase):
    def test_projects_only_saved_enrollment_for_the_selected_crew(self):
        from starlette.requests import Request

        server = _import_server()
        info = {
            "status": "stopped",
            "created_at": "2026-12-07T00:00:00+00:00",
            "dashboard_port": 64058,
            "dashboard_route_pending": True,
            "cookie": "private",
            "deployed_agents": ["ghost", "banshee"],
            "enrolled_agents": ["legacy"],
            "member_bindings": {"banshee": {"slug": "reviewer", "slot_key": "internal"}},
        }
        scope = _make_scope("GET", "/internal/crews/alpha/bots")
        with (
            patch.object(server, "_get_crew", return_value=info) as get_crew,
            patch.object(server, "_ensure_crew_running") as wake,
            patch.object(server, "_refresh_cookie") as refresh,
        ):
            response = _run(server._handle_internal_crew_bots_get(Request(scope, _receive)))
        get_crew.assert_called_once_with("alpha")
        wake.assert_not_called()
        refresh.assert_not_called()
        self.assertEqual(json.loads(response.body), {
            "bots": [
                {"role": "banshee", "slug": "reviewer", "enrollment": "verified"},
                {"role": "ghost", "slug": None, "enrollment": "unverified"},
                {"role": "legacy", "slug": None, "enrollment": "unverified"},
            ],
            "inventory_known": True,
            "crew_instance": info["created_at"],
            "dashboard_port": None,
        })
