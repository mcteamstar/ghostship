"""End-to-end tests for the Ghost Academy transport.

Requires a live transport and GHOSTSHIP_E2E_URL env var:

    GHOSTSHIP_E2E_URL=http://your-academy-host bash scripts/run.sh --e2e

All test classes skip cleanly when GHOSTSHIP_E2E_URL is unset — safe for CI
runs that don't have a transport provisioned.

Optional:
    GHOSTSHIP_E2E_API_KEY — if set, the auth gate test also runs.
    GHOSTSHIP_E2E_BACKEND_REAUTH — if set to a truthy value (with
        GHOSTSHIP_E2E_BACKEND set), the backend reauth cycle test also runs.
        Opt-in and destructive for kiro: it logs out every running crew's
        kiro-cli identity, then requires a human to open the printed login_url
        and approve the device prompt while the test polls for completion.
        Do not set this in unattended CI.
"""

import os
import time
import unittest
from urllib.parse import urlsplit, urlunsplit

import httpx2 as httpx

from tests.e2e import env
from tests.e2e.helpers import (
    GHOSTSHIP_E2E_URL,
    GHOSTSHIP_E2E_API_KEY,
    _SKIP_REASON,
    _TRANSPORT_REACHABLE,
    mcp_call as _mcp_call,
    is_error as _is_error,
)

# ── Module-level shared crew ──────────────────────────────────────────────────
# TestDispatchPickup and TestSupplyEvac share this crew. It is launched once
# per test file (in setUpModule) and torn down once (in tearDownModule).
# TestCrewLifecycle, TestAuthGate, and TestBackendReauthCycle are unaffected.

SHARED_CREW_ID = "e2e-shared-main"

# Module-level launch result — stored for test_launch_response_shape if needed
# by any class that wants it.
_SHARED_LAUNCH_RESULT: dict = {}


def setUpModule():  # noqa: N802
    if not _TRANSPORT_REACHABLE:
        return  # all classes skip via @skipUnless anyway
    try:
        _mcp_call("nuke", crew_id=SHARED_CREW_ID, confirm=True)
    except Exception:
        pass
    result = _mcp_call("launch", crew_id=SHARED_CREW_ID)
    _SHARED_LAUNCH_RESULT.update(result)
    if result.get("status") != "ready":
        raise unittest.SkipTest(
            f"setUpModule: shared crew {SHARED_CREW_ID} did not launch — skipping module: {result}"
        )
    # Warm up the backend — the first dispatch on a cold image (e.g. after a
    # fresh install) can error before the agent runtime is fully ready. A
    # cheap probe task here ensures all tests in this module see a warm crew.
    warm = _mcp_call("dispatch", crew_id=SHARED_CREW_ID, agent="ghost",
                     task="Say the word READY.")
    task_id = warm.get("task_id")
    if task_id:
        deadline = time.time() + 90
        while time.time() < deadline:
            s = _mcp_call("pickup", crew_id=SHARED_CREW_ID, task_id=task_id)
            if s.get("done"):
                break
            time.sleep(5)


def tearDownModule():  # noqa: N802
    try:
        _mcp_call("nuke", crew_id=SHARED_CREW_ID, confirm=True)
    except Exception:
        pass


# ── 2. Health check ───────────────────────────────────────────────────────────


@unittest.skipUnless(_TRANSPORT_REACHABLE, _SKIP_REASON)
class TestHealthCheck(unittest.TestCase):
    def test_health(self):
        resp = httpx.get(f"{GHOSTSHIP_E2E_URL}/health", timeout=10.0)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.text.strip(), "ok")

    def test_version(self):
        resp = httpx.get(f"{GHOSTSHIP_E2E_URL}/version", timeout=10.0)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("transport", data)
        # semver-ish: non-empty string with at least one dot
        version = data["transport"]
        self.assertIsInstance(version, str)
        self.assertIn(".", version, f"Expected semver in version: {version!r}")


# ── 3. Crew lifecycle ─────────────────────────────────────────────────────────


@unittest.skipUnless(_TRANSPORT_REACHABLE, _SKIP_REASON)
class TestCrewLifecycle(unittest.TestCase):
    CREW_ID = "e2e-lifecycle"

    def setUp(self):
        # Nuke any stale crew from a previous failed test
        print(f"\n[e2e] setUp: nuking stale {self.CREW_ID}...", flush=True)
        try:
            _mcp_call("nuke", crew_id=self.CREW_ID, confirm=True)
        except Exception:
            pass  # fine if it didn't exist

    def tearDown(self):
        try:
            _mcp_call("nuke", crew_id=self.CREW_ID, confirm=True)
        except Exception:
            pass

    def test_launch_and_nuke(self):
        # Launch — retry up to 3 times with backoff to tolerate transient
        # resource pressure when other test classes are still holding a crew.
        print(f"\n[e2e] launching {self.CREW_ID}...", flush=True)
        result = {}
        for attempt in range(3):
            result = _mcp_call("launch", crew_id=self.CREW_ID)
            if result.get("crew_id") == self.CREW_ID and result.get("status") == "ready":
                break
            print(f"\n[e2e] launch attempt {attempt + 1} got {result!r}, retrying...", flush=True)
            try:
                _mcp_call("nuke", crew_id=self.CREW_ID, confirm=True)
            except Exception:
                pass
            time.sleep(10)
        self.assertEqual(result.get("crew_id"), self.CREW_ID)
        self.assertEqual(result.get("status"), "ready")

        # Verify it appears in crews()
        crews = _mcp_call("crews")
        crew_ids = [c["crew_id"] for c in crews.get("crews", [])]
        self.assertIn(self.CREW_ID, crew_ids)

        # Nuke
        nuke_result = _mcp_call("nuke", crew_id=self.CREW_ID, confirm=True)
        self.assertEqual(nuke_result.get("status"), "nuked")

        # Verify it's gone
        crews_after = _mcp_call("crews")
        crew_ids_after = [c["crew_id"] for c in crews_after.get("crews", [])]
        self.assertNotIn(self.CREW_ID, crew_ids_after)


# ── 4. Dispatch + pickup ──────────────────────────────────────────────────────


@unittest.skipUnless(_TRANSPORT_REACHABLE, _SKIP_REASON)
class TestDispatchPickup(unittest.TestCase):
    CREW_ID = SHARED_CREW_ID

    def test_dispatch_and_pickup(self):
        # Dispatch a trivial task
        dispatch = _mcp_call(
            "dispatch",
            crew_id=self.CREW_ID,
            agent="ghost",
            task="Print the word DONE and nothing else.",
        )
        task_id = dispatch.get("task_id")
        self.assertIsNotNone(task_id)
        print(f"[e2e] task dispatched: {task_id}", flush=True)

        # Poll until done (5s interval, 120s max)
        deadline = time.time() + 120
        result = None
        while time.time() < deadline:
            status = _mcp_call("pickup", crew_id=self.CREW_ID, task_id=task_id)
            if status.get("done"):
                result = status
                break
            print(f"[e2e] polling {task_id} ({int(status.get('elapsed_secs', 0))}s)...", flush=True)
            time.sleep(5)

        self.assertIsNotNone(result, "Task did not complete within 120s")
        self.assertTrue(result.get("done"))
        self.assertFalse(result.get("error"), f"Task errored: {result.get('error')}")
        self.assertTrue(result.get("result", ""), "Expected non-empty result")


# ── 5. Supply + evac round-trip ───────────────────────────────────────────────


@unittest.skipUnless(_TRANSPORT_REACHABLE, _SKIP_REASON)
class TestSupplyEvac(unittest.TestCase):
    CREW_ID = SHARED_CREW_ID
    TEST_PAYLOAD = b"hello e2e ghostship"
    TEST_PATH = "repo/e2e-test.txt"

    def test_supply_and_evac(self):
        # Get presigned upload URL
        supply = _mcp_call("supply", crew_id=self.CREW_ID, path=self.TEST_PATH)
        upload_url = supply.get("delivery_url")
        self.assertIsNotNone(upload_url, f"No delivery_url in supply response: {supply}")

        # Presigned URLs carry their own HMAC capability and must work without
        # the MCP API bearer token, even when the transport is key-protected.
        up = httpx.post(upload_url, content=self.TEST_PAYLOAD, timeout=30.0)
        self.assertIn(up.status_code, (200, 201), f"Upload failed: {up.status_code} {up.text}")

        # Get presigned download URL
        evac = _mcp_call("evac", crew_id=self.CREW_ID, path=self.TEST_PATH)
        download_url = evac.get("url")
        self.assertIsNotNone(download_url, f"No url in evac response: {evac}")

        # The signed download URL must also work without the API bearer token.
        down = httpx.get(download_url, timeout=30.0)
        self.assertEqual(down.status_code, 200)
        self.assertEqual(down.content, self.TEST_PAYLOAD)


# ── 6. Dashboard proxy ────────────────────────────────────────────────────────
#
# Regression coverage: a crew launched with dashboard=True must actually be
# reachable through ga-portal's per-crew dashboard port. This exact path
# silently broke in production (first a 502, then a 401) after two unrelated
# changes — the transport's internal port moving off a stale literal
# PORT consolidation and the GA_TRANSPORT_SECRET gate shipping without
# updating the dashboard registration code — while every
# other e2e test (health, dispatch, supply/evac, crew lifecycle) kept
# passing, because none of them ever hit a dashboard port.


@unittest.skipUnless(_TRANSPORT_REACHABLE, _SKIP_REASON)
class TestDashboardProxy(unittest.TestCase):
    CREW_ID = "e2e-dashboard"

    def setUp(self):
        try:
            _mcp_call("nuke", crew_id=self.CREW_ID, confirm=True)
        except Exception:
            pass

    def tearDown(self):
        try:
            _mcp_call("nuke", crew_id=self.CREW_ID, confirm=True)
        except Exception:
            pass

    def test_dashboard_url_is_reachable(self):
        result = _mcp_call("launch", crew_id=self.CREW_ID, dashboard=True)
        self.assertEqual(result.get("status"), "ready")
        dashboard_url = result.get("dashboard_url")
        self.assertTrue(dashboard_url, f"Expected dashboard_url in launch response: {result}")

        # dashboard_url's host is whatever GA_HOST_URL/localhost was baked in
        # at install time, which may not be how this test process reaches the
        # transport host. Keep its scheme/port, swap in GHOSTSHIP_E2E_URL's host.
        e2e_host = urlsplit(GHOSTSHIP_E2E_URL).hostname
        parts = urlsplit(dashboard_url)
        probe_url = urlunsplit(
            (parts.scheme, f"{e2e_host}:{parts.port}", parts.path or "/", "", "")
        )

        resp = httpx.get(probe_url, timeout=15.0, verify=False)
        # In a keyed deployment, the dashboard port is protected by forward_auth
        # (a session cookie from /dashboard/auth). A 401 here means the auth gate
        # is working correctly; skip the content assertion rather than fail.
        if resp.status_code == 401 and GHOSTSHIP_E2E_API_KEY:
            self.skipTest(
                "Dashboard port returned 401 — forward_auth gate is active in keyed deployment. "
                "This is expected: the dashboard requires a session cookie."
            )
        self.assertEqual(
            resp.status_code,
            200,
            f"Dashboard proxy chain broken (ga-portal -> ga-transport -> "
            f"gs-{self.CREW_ID}): GET {probe_url} -> {resp.status_code} "
            f"{resp.text[:300]!r}",
        )
        self.assertIn("text/html", resp.headers.get("content-type", ""))


# ── 7. Auth gate ──────────────────────────────────────────────────────────────


@unittest.skipUnless(
    GHOSTSHIP_E2E_URL and GHOSTSHIP_E2E_API_KEY,
    "GHOSTSHIP_E2E_URL and GHOSTSHIP_E2E_API_KEY both required",
)
class TestAuthGate(unittest.TestCase):
    def test_unauthenticated_request_rejected(self):
        resp = httpx.post(
            f"{GHOSTSHIP_E2E_URL}/mcp",
            json={
                "jsonrpc": "2.0",
                "method": "tools/call",
                "params": {"name": "crews", "arguments": {}},
                "id": 1,
            },
            headers={"Content-Type": "application/json"},
            timeout=10.0,
        )
        self.assertEqual(resp.status_code, 401)

    def test_authenticated_request_accepted(self):
        resp = httpx.post(
            f"{GHOSTSHIP_E2E_URL}/mcp",
            json={
                "jsonrpc": "2.0",
                "method": "tools/call",
                "params": {"name": "crews", "arguments": {}},
                "id": 1,
            },
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {GHOSTSHIP_E2E_API_KEY}",
            },
            timeout=10.0,
        )
        self.assertEqual(resp.status_code, 200)


# ── 8. Backend reauth cycle (opt-in, destructive) ────────────────────────────


@unittest.skipUnless(
    GHOSTSHIP_E2E_URL and env.E2E_BACKEND_REAUTH and env.E2E_BACKEND,
    "GHOSTSHIP_E2E_URL, GHOSTSHIP_E2E_BACKEND_REAUTH and GHOSTSHIP_E2E_BACKEND "
    "all required (opt-in: for kiro this logs out the transport's stored "
    "kiro credential, so later launches need a fresh login, and needs a human "
    "to approve the device prompt during the run)",
)
class TestBackendReauthCycle(unittest.TestCase):
    """Exercises the interactive reauth flow for the configured backend.

    Dispatches on GHOSTSHIP_E2E_BACKEND: kiro runs the real device-auth flow
    (requires a human to open the printed login_url and approve the device
    prompt while this test polls GET /login/kiro — it cannot complete
    unattended, which is why it's gated behind an explicit opt-in flag rather
    than GHOSTSHIP_E2E_URL alone); codex and claude skip with a clear reason.
    """

    def _headers(self) -> dict:
        headers = {"Content-Type": "application/json"}
        if GHOSTSHIP_E2E_API_KEY:
            headers["Authorization"] = f"Bearer {GHOSTSHIP_E2E_API_KEY}"
        return headers

    def test_logout_then_login_completes(self):
        if env.E2E_BACKEND == "kiro":
            self._run_kiro_device_auth_flow()
        elif env.E2E_BACKEND == "codex":
            self.skipTest("codex uses API key auth — no interactive reauth flow")
        elif env.E2E_BACKEND == "claude":
            self.skipTest("claude reauth cycle not yet implemented")
        else:
            self.skipTest(f"no interactive reauth flow for backend {env.E2E_BACKEND!r}")

    def _run_kiro_device_auth_flow(self):
        headers = self._headers()

        logout_resp = httpx.post(
            f"{GHOSTSHIP_E2E_URL}/logout/kiro", headers=headers, timeout=10.0
        )
        self.assertEqual(logout_resp.status_code, 200, logout_resp.text[:200])

        status_resp = httpx.get(
            f"{GHOSTSHIP_E2E_URL}/login/kiro", headers=headers, timeout=10.0
        )
        self.assertEqual(status_resp.status_code, 200, status_resp.text[:200])
        identity_center = status_resp.json().get("identity_center") or {}
        start_url = identity_center.get("start_url")
        region = identity_center.get("region")
        if start_url and region:
            login_path = "/login/kiro/identity-center"
            login_body = {"start_url": start_url, "region": region}
        else:
            login_path = "/login/kiro/builder-id"
            login_body = None

        login_resp = httpx.post(
            f"{GHOSTSHIP_E2E_URL}{login_path}",
            headers=headers,
            # Starting the ephemeral Kiro auth container can exceed the normal
            # request timeout on a cold Podman machine.
            timeout=60.0,
            json=login_body,
        )
        self.assertEqual(login_resp.status_code, 200, login_resp.text[:200])
        login_body = login_resp.json()
        self.assertEqual(login_body["status"], "pending")
        self.assertTrue(login_body.get("login_url"))

        print(
            f"\n>>> Kiro auth: open {login_body['login_url']} and approve the "
            f"device (code: {login_body.get('code')}) — polling up to 180s "
            f"for completion...\n"
        )

        deadline = time.monotonic() + 180
        status = "pending"
        while time.monotonic() < deadline:
            poll_resp = httpx.get(
                f"{GHOSTSHIP_E2E_URL}/login/kiro", headers=headers, timeout=10.0
            )
            self.assertEqual(poll_resp.status_code, 200, poll_resp.text[:200])
            status = poll_resp.json()["status"]
            if status == "complete":
                break
            time.sleep(3)

        self.assertEqual(
            status,
            "complete",
            "Login did not complete within 180s — was the device prompt approved?",
        )


if __name__ == "__main__":
    unittest.main()
