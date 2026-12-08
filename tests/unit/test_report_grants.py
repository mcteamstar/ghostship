"""Unit tests for TRN-413 — native Bot review report grant endpoints.

Covers:
  _handle_internal_crew_bots_report_grant_post:
    - issues a grant and stores it in the registry
    - rejects missing bot_id / slug
    - 404 for unknown crew

  _handle_internal_crew_bots_reports_get:
    - returns denied when no grant exists
    - cross-crew role not in grants → denied
    - stale crew_instance → 409
    - expired grant → denied+expired
    - stopped crew → 503
    - unknown crew → 404
    - gateway 200 → safe metadata only (goal text, body stripped)
    - Cache-Control: no-store on successful response
    - gateway 404 → supported=False (older gateway)
    - gateway 405 → supported=False
    - gateway 403 → denied+gateway_denied
    - crew recreation under same name → 409 (stale grant)

  Crew.report_grants serialisation round-trip.
"""

from __future__ import annotations

import asyncio
import json
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from starlette.requests import Request

import transport.server as _s
from transport.crew import Crew


# ── helpers ───────────────────────────────────────────────────────────────────

def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


def _make_scope(method: str, path: str, query: bytes = b"") -> dict:
    return {
        "type": "http",
        "method": method.upper(),
        "path": path,
        "query_string": query,
        "headers": [],
    }


def _make_receive(body: bytes = b""):
    async def _recv():
        return {"type": "http.request", "body": body, "more_body": False}
    return _recv


def _json_receive(payload: dict) -> callable:
    return _make_receive(json.dumps(payload).encode())


# Minimal crew entry used by most tests.
_BASE_CREW = {
    "container": "gs-test-crew",
    "volume": "gs-vol-test-crew",
    "home_volume": "gs-home-test-crew",
    "port": 5476,
    "cookie": "test-cookie-value",
    "status": "running",
    "comp": "spec-ops",
    "acp_backend": "kiro",
    "acp_profile": "default",
    "created_at": "2026-12-07T10:00:00Z",
    "last_used": 0.0,
    "admiral_secret_id": "",
    "crew_image_version": "0.15.0-spec-ops",
    "enrolled_agents": ["banshee"],
    "member_bindings": {
        "banshee": {"slug": "banshee-abc123", "thread": "t1", "member": "member-banshee"}
    },
    "report_grants": {},
}

_GRANT = {
    "bot_id": "native-b1",
    "slug": "banshee-abc123",
    "crew_instance": "2026-12-07T10:00:00Z",
    "approved_at": "2026-12-07T10:01:00Z",
    "expires_at": None,
}


def _crew_with_grant(role: str = "banshee", grant: dict | None = None,
                     status: str = "running",
                     crew_instance: str = "2026-12-07T10:00:00Z") -> dict:
    entry = dict(_BASE_CREW)
    entry["status"] = status
    entry["created_at"] = crew_instance
    entry["report_grants"] = {role: grant or dict(_GRANT)}
    return {"test-crew": entry}


def _gw_response(status: int, body) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status
    resp.json = MagicMock(return_value=body)
    return resp


# ── Crew serialisation ────────────────────────────────────────────────────────

class TestCrewReportGrantsField(unittest.TestCase):
    def test_round_trip_empty(self):
        crew = Crew(crew_id="x", container="c", volume="v", home_volume="hv")
        d = crew.to_dict()
        self.assertNotIn("report_grants", d, "empty grants omitted from to_dict")
        c2 = Crew.from_dict("x", d)
        self.assertEqual(c2.report_grants, {})

    def test_round_trip_with_grant(self):
        grant = {"bot_id": "b1", "slug": "s1", "crew_instance": "2026-12-07T10:00:00Z",
                 "approved_at": "2026-12-07T10:01:00Z", "expires_at": None}
        crew = Crew(crew_id="x", container="c", volume="v", home_volume="hv",
                    report_grants={"banshee": grant})
        d = crew.to_dict()
        self.assertEqual(d["report_grants"], {"banshee": grant})
        c2 = Crew.from_dict("x", d)
        self.assertEqual(c2.report_grants["banshee"]["bot_id"], "b1")


# ── Grant POST ────────────────────────────────────────────────────────────────

class TestReportGrantPost(unittest.TestCase):
    def _call(self, path: str, body: dict, registry: dict | None = None):
        reg = registry or {"crews": {"test-crew": dict(_BASE_CREW)}}
        scope = _make_scope("POST", path)
        req = Request(scope, _json_receive(body))
        with patch.object(_s, "_get_crew", side_effect=lambda cid: reg["crews"][cid]), \
             patch.object(_s, "_load_registry", return_value=reg), \
             patch.object(_s, "_save_registry"):
            return _run(_s._handle_internal_crew_bots_report_grant_post(req))

    def test_issues_grant_and_returns_ok(self):
        resp = self._call(
            "/internal/crews/test-crew/bots/banshee/report-grant",
            {"bot_id": "native-b1", "slug": "banshee-abc123"},
        )
        self.assertEqual(resp.status_code, 200)
        body = json.loads(resp.body)
        self.assertTrue(body.get("ok"))
        self.assertEqual(body.get("role"), "banshee")

    def test_missing_bot_id_returns_400(self):
        resp = self._call(
            "/internal/crews/test-crew/bots/banshee/report-grant",
            {"slug": "banshee-abc123"},
        )
        self.assertEqual(resp.status_code, 400)

    def test_missing_slug_returns_400(self):
        resp = self._call(
            "/internal/crews/test-crew/bots/banshee/report-grant",
            {"bot_id": "b1"},
        )
        self.assertEqual(resp.status_code, 400)

    def test_unknown_crew_returns_404(self):
        resp = self._call(
            "/internal/crews/no-such-crew/bots/banshee/report-grant",
            {"bot_id": "b1", "slug": "s1"},
        )
        self.assertEqual(resp.status_code, 404)

    def test_invalid_slug_returns_400(self):
        resp = self._call(
            "/internal/crews/test-crew/bots/banshee/report-grant",
            {"bot_id": "b1", "slug": "../../etc/passwd"},
        )
        self.assertEqual(resp.status_code, 400)

    def test_slug_with_space_returns_400(self):
        resp = self._call(
            "/internal/crews/test-crew/bots/banshee/report-grant",
            {"bot_id": "b1", "slug": "valid slug with space"},
        )
        self.assertEqual(resp.status_code, 400)


# ── Reports GET ───────────────────────────────────────────────────────────────

class TestReportGrantsGet(unittest.TestCase):
    def _call(self, path: str, crews: dict, gateway_resp=None, query: bytes = b""):
        scope = _make_scope("GET", path, query)
        req = Request(scope, _make_receive())

        def _mock_get_crew(cid):
            if cid not in crews:
                raise KeyError(cid)
            return crews[cid]

        if gateway_resp is not None:
            mock_client = AsyncMock()
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=False)
            mock_client.get = AsyncMock(return_value=gateway_resp)
            httpx_ctx = patch("transport.server.httpx",
                              new=MagicMock(AsyncClient=MagicMock(return_value=mock_client)))
        else:
            httpx_ctx = patch("transport.server.httpx", new=MagicMock())

        with patch.object(_s, "_get_crew", side_effect=_mock_get_crew), httpx_ctx:
            return _run(_s._handle_internal_crew_bots_reports_get(req))

    # ── no grant ──────────────────────────────────────────────────────────────

    def test_no_grant_returns_denied(self):
        entry = dict(_BASE_CREW)
        entry["report_grants"] = {}
        resp = self._call("/internal/crews/test-crew/bots/banshee/reports",
                          {"test-crew": entry})
        self.assertEqual(resp.status_code, 200)
        body = json.loads(resp.body)
        self.assertEqual(body["reports"], [])
        self.assertTrue(body.get("denied"))
        self.assertEqual(body.get("reason"), "no_grant")

    # ── cross-crew: different role not in grants ───────────────────────────────

    def test_cross_crew_role_no_grant_denied(self):
        """Grant exists for banshee but request is for wraith."""
        resp = self._call("/internal/crews/test-crew/bots/wraith/reports",
                          _crew_with_grant("banshee"))
        body = json.loads(resp.body)
        self.assertTrue(body.get("denied"))
        self.assertEqual(body.get("reason"), "no_grant")

    # ── stale grant (crew_instance changed) ───────────────────────────────────

    def test_stale_crew_instance_returns_409(self):
        grant = dict(_GRANT)
        grant["crew_instance"] = "2026-12-06T10:00:00Z"  # old instance
        resp = self._call("/internal/crews/test-crew/bots/banshee/reports",
                          _crew_with_grant(grant=grant))
        self.assertEqual(resp.status_code, 409)

    # ── expired grant ─────────────────────────────────────────────────────────

    def test_expired_grant_returns_denied(self):
        grant = dict(_GRANT)
        grant["expires_at"] = "2020-01-01T00:00:00Z"
        resp = self._call("/internal/crews/test-crew/bots/banshee/reports",
                          _crew_with_grant(grant=grant))
        body = json.loads(resp.body)
        self.assertTrue(body.get("denied"))
        self.assertEqual(body.get("reason"), "expired")

    # ── stopped crew ──────────────────────────────────────────────────────────

    def test_stopped_crew_returns_503(self):
        resp = self._call("/internal/crews/test-crew/bots/banshee/reports",
                          _crew_with_grant(status="stopped"))
        self.assertEqual(resp.status_code, 503)

    # ── unknown crew ──────────────────────────────────────────────────────────

    def test_unknown_crew_returns_404(self):
        resp = self._call("/internal/crews/no-such-crew/bots/banshee/reports",
                          {"test-crew": dict(_BASE_CREW)})
        self.assertEqual(resp.status_code, 404)

    # ── gateway 200 — safe metadata projection ────────────────────────────────

    def test_gateway_200_returns_safe_metadata_only(self):
        gw_body = {
            "reports": [{
                "id": "r1",
                "created_at": "2026-12-07T11:00:00Z",
                "verdict": "APPROVED",
                "type": "review",
                "dashboard_url": "http://localhost:64059/bots/banshee",
                # these must be stripped:
                "goal": "Find all security bugs",
                "body": "FINDING: SQL injection...",
                "findings": ["SQL injection"],
                "evidence": {"k": "v"},
            }],
            "has_more": False,
        }
        resp = self._call("/internal/crews/test-crew/bots/banshee/reports",
                          _crew_with_grant(), _gw_response(200, gw_body))
        self.assertEqual(resp.status_code, 200)
        body = json.loads(resp.body)
        self.assertTrue(body.get("supported"))
        self.assertFalse(body.get("denied"))
        reports = body.get("reports", [])
        self.assertEqual(len(reports), 1)
        r = reports[0]
        self.assertEqual(r["report_id"], "r1")
        self.assertEqual(r["verdict"], "APPROVED")
        self.assertEqual(r["dashboard_url"], "http://localhost:64059/bots/banshee")
        # goal text, body, findings, evidence must be absent
        for forbidden in ("goal", "body", "findings", "evidence"):
            self.assertNotIn(forbidden, r, f"{forbidden!r} must not appear in Radar response")

    def test_response_cache_control_no_store(self):
        gw_body = {"reports": [], "has_more": False}
        resp = self._call("/internal/crews/test-crew/bots/banshee/reports",
                          _crew_with_grant(), _gw_response(200, gw_body))
        cc = resp.headers.get("cache-control", "")
        self.assertEqual(cc, "no-store")

    # ── gateway 404 / 405 — older gateway ─────────────────────────────────────

    def test_gateway_404_returns_unsupported(self):
        resp = self._call("/internal/crews/test-crew/bots/banshee/reports",
                          _crew_with_grant(), _gw_response(404, {}))
        body = json.loads(resp.body)
        self.assertFalse(body.get("supported"))
        self.assertEqual(body.get("reports"), [])

    def test_gateway_405_returns_unsupported(self):
        resp = self._call("/internal/crews/test-crew/bots/banshee/reports",
                          _crew_with_grant(), _gw_response(405, {}))
        body = json.loads(resp.body)
        self.assertFalse(body.get("supported"))

    # ── gateway 403 — grant denied ────────────────────────────────────────────

    def test_gateway_403_returns_denied(self):
        resp = self._call("/internal/crews/test-crew/bots/banshee/reports",
                          _crew_with_grant(), _gw_response(403, {}))
        body = json.loads(resp.body)
        self.assertTrue(body.get("supported"))
        self.assertTrue(body.get("denied"))
        self.assertEqual(body.get("reason"), "gateway_denied")

    # ── crew recreation under same name ───────────────────────────────────────

    def test_crew_recreation_same_name_stale_grant(self):
        """After nuke+relaunch under same crew_id the crew_instance changes → 409."""
        grant = dict(_GRANT)
        grant["crew_instance"] = "2026-12-06T08:00:00Z"   # old launch
        resp = self._call("/internal/crews/test-crew/bots/banshee/reports",
                          _crew_with_grant(grant=grant, crew_instance="2026-12-07T10:00:00Z"))
        self.assertEqual(resp.status_code, 409)

    # ── additional robustness cases ───────────────────────────────────────────

    def test_malformed_expires_at_returns_denied(self):
        """A malformed expires_at value must fail closed, not grant access."""
        grant = dict(_GRANT)
        grant["expires_at"] = "not-a-date"
        resp = self._call("/internal/crews/test-crew/bots/banshee/reports",
                          _crew_with_grant(grant=grant))
        body = json.loads(resp.body)
        self.assertTrue(body.get("denied"))
        self.assertEqual(body.get("reason"), "expired")

    def test_non_integer_page_returns_200_not_500(self):
        """A non-integer page query param must not raise ValueError → 500."""
        gw_body = {"reports": [], "has_more": False}
        resp = self._call("/internal/crews/test-crew/bots/banshee/reports",
                          _crew_with_grant(), _gw_response(200, gw_body),
                          query=b"page=abc")
        # Must not 500; falls back to page=1 and returns valid JSON.
        self.assertEqual(resp.status_code, 200)
        body = json.loads(resp.body)
        self.assertEqual(body.get("reports"), [])

    def test_gateway_bare_list_response_no_500(self):
        """Gateway returning a bare JSON array must not raise AttributeError."""
        gw_body = [{"id": "r1", "verdict": "APPROVED", "created_at": "2026-12-07T11:00:00Z",
                    "type": "review", "dashboard_url": "http://localhost:64059/"}]
        resp = self._call("/internal/crews/test-crew/bots/banshee/reports",
                          _crew_with_grant(), _gw_response(200, gw_body))
        self.assertEqual(resp.status_code, 200)
        body = json.loads(resp.body)
        self.assertEqual(len(body.get("reports", [])), 1)
        self.assertFalse(body.get("has_more"))
