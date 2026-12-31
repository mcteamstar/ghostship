"""The Kiro sign-in through a login container's gateway (TRN-440 section 4)."""
import asyncio
import time
import unittest
from unittest import mock

import httpx2 as httpx
from starlette.applications import Starlette
from starlette.routing import Route
from starlette.testclient import TestClient

from transport import kas_login_api, login


def _pending(**extra):
    base = {
        "container": "ga-login-x",
        "state": "waiting",
        "started_at": time.time(),
        "kas": True,
        "login_id": "L1",
        "base_url": "http://ga-login-x:5476",
        "cookie": "owner",
        "method": "builder-id",
        "provider": None,
        "profile": "default",
    }
    base.update(extra)
    return base


def _run_coro(coro):
    """asyncio.run() clears the thread's event loop. Install a fresh loop afterwards
    so later asyncio.get_event_loop() callers in this process still work."""
    import asyncio

    try:
        return asyncio.run(coro)
    finally:
        asyncio.set_event_loop(asyncio.new_event_loop())


class TestKasLoginGet(unittest.TestCase):
    def setUp(self):
        self.flow = login.KIRO_FLOW
        self.flow._pending = None
        self.podman = mock.Mock()
        self.request = mock.Mock()
        self.store = mock.Mock()
        self.patches = [
            mock.patch.object(login, "_cred_store", self.store),
            mock.patch.object(login, "_nuke_pending_container", mock.Mock()),
            mock.patch.object(login, "_forget_kiro_signin_state", mock.Mock()),
            mock.patch.object(login._security, "audit_auth_event", mock.Mock()),
            mock.patch.object(login, "_request_source", mock.Mock(return_value="test")),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.flow._pending = None

    def _get(self, pending):
        self.flow._pending = pending
        return _run_coro(login._handle_kas_login_get(self.request, pending, self.podman))

    def _body(self, response):
        import json
        return json.loads(response.body)

    def test_pending_keeps_the_flow_and_stores_nothing(self):
        pending = _pending()
        with mock.patch.object(self.flow, "kas_poll", return_value={"status": "pending"}):
            response = self._get(pending)
        self.assertEqual(self._body(response), {"status": "pending"})
        self.assertIs(self.flow._pending, pending)
        self.store.put.assert_not_called()

    def test_starting_flow_without_a_login_id_reports_pending(self):
        # A poll that lands while the login container is still coming up must
        # not touch the gateway: login_id/base_url/cookie are not set yet.
        pending = _pending(state="starting")
        for key in ("login_id", "base_url", "cookie"):
            pending.pop(key)
        with mock.patch.object(self.flow, "kas_poll") as kas_poll:
            response = self._get(pending)
        kas_poll.assert_not_called()
        self.assertEqual(self._body(response), {"status": "pending"})
        self.assertIs(self.flow._pending, pending)
        self.store.put.assert_not_called()

    def test_choose_profile_is_answered_with_the_first_offered_profile(self):
        pending = _pending()
        polls = [
            {"status": "choose_profile", "profiles": [{"arn": "arn:one"}, {"arn": "arn:two"}]},
            {"status": "authorized", "provider": "Enterprise"},
        ]
        seen = []

        def kas_poll(podman, pend, profile_arn=None):
            seen.append(profile_arn)
            return polls.pop(0)

        with mock.patch.object(self.flow, "kas_poll", side_effect=kas_poll), \
                mock.patch.object(self.flow, "kas_bundle", return_value="YmFzZTY0"), \
                mock.patch.object(self.flow, "commit_if_current", wraps=self.flow.commit_if_current):
            response = self._get(pending)
        self.assertEqual(seen, [None, "arn:one"])
        self.assertEqual(self._body(response)["status"], "complete")

    def test_authorized_stores_the_vault_bundle_under_the_profile(self):
        pending = _pending(method="identity-center",
                           provider={"start_url": "https://d-1.awsapps.com/start/#/", "region": "us-east-1"},
                           profile="corp")
        with mock.patch.object(self.flow, "kas_poll", return_value={"status": "authorized"}), \
                mock.patch.object(self.flow, "kas_bundle", return_value="YmFzZTY0"), \
                mock.patch.object(self.flow, "commit_if_current", wraps=self.flow.commit_if_current):
            response = self._get(pending)
        self.assertEqual(self._body(response), {"status": "complete"})
        self.store.put.assert_called_once()
        args, kwargs = self.store.put.call_args
        self.assertEqual(args[0], "kiro")
        self.assertEqual(args[1], "identity-center")
        self.assertEqual(args[2], b"YmFzZTY0")
        self.assertEqual(kwargs["profile"], "corp")
        self.assertEqual(kwargs["provider"]["region"], "us-east-1")
        self.assertIsNone(self.flow._pending)

    def test_expired_sign_in_ends_the_flow_with_an_error(self):
        pending = _pending()
        with mock.patch.object(self.flow, "kas_poll", return_value={"status": "expired"}):
            response = self._get(pending)
        self.assertEqual(response.status_code, 502)
        self.assertEqual(self._body(response)["status"], "error")
        self.assertIsNone(self.flow._pending)
        self.store.put.assert_not_called()

    def test_authorized_without_a_vault_is_an_error_and_stores_nothing(self):
        pending = _pending()
        with mock.patch.object(self.flow, "kas_poll", return_value={"status": "authorized"}), \
                mock.patch.object(self.flow, "kas_bundle", return_value=""):
            response = self._get(pending)
        self.assertEqual(response.status_code, 502)
        self.store.put.assert_not_called()
        self.assertIsNone(self.flow._pending)

    def test_gateway_error_on_poll_is_reported_and_ends_the_flow(self):
        pending = _pending()
        with mock.patch.object(self.flow, "kas_poll",
                               return_value={"status": "error", "error": "Kiro auth service is unreachable."}):
            response = self._get(pending)
        self.assertEqual(response.status_code, 502)
        self.assertIn("unreachable", self._body(response)["error"])
        self.assertIsNone(self.flow._pending)

    def test_expired_poll_removes_the_login_container(self):
        pending = _pending()
        with mock.patch.object(self.flow, "kas_poll", return_value={"status": "expired"}):
            self._get(pending)
        login._nuke_pending_container.assert_called_once_with(self.flow, self.podman, pending)
        self.assertIsNone(self.flow._pending)

    def test_error_poll_removes_the_login_container(self):
        pending = _pending()
        with mock.patch.object(self.flow, "kas_poll", return_value={"status": "error", "error": "boom"}):
            self._get(pending)
        login._nuke_pending_container.assert_called_once_with(self.flow, self.podman, pending)
        self.assertIsNone(self.flow._pending)

    def test_transport_error_on_poll_takes_the_same_cleanup_path(self):
        pending = _pending()

        def unreachable(request):
            raise httpx.ConnectError("connection refused", request=request)

        def fake_client(base_url, cookie):
            return httpx.Client(base_url=base_url, transport=httpx.MockTransport(unreachable))

        # No mock on kas_poll: the real gateway client turns the transport error into a poll error.
        with mock.patch.object(kas_login_api, "_client", side_effect=fake_client):
            response = self._get(pending)
        self.assertEqual(response.status_code, 502)
        self.assertIn("unreachable", self._body(response)["error"])
        login._nuke_pending_container.assert_called_once_with(self.flow, self.podman, pending)
        self.assertIsNone(self.flow._pending)


class TestKasFlowMarker(unittest.TestCase):
    def test_a_started_flow_is_marked_kas_so_polls_use_the_gateway(self):
        flow = login.KiroLoginFlow()
        seen = {}

        def start(podman):
            seen["pending"] = dict(flow._pending)
            raise RuntimeError("stop after the marker")

        flow.start_container = start
        with mock.patch.object(login.KiroLoginFlow, "start_container", side_effect=start):
            flow.initiate(mock.Mock(), method="builder-id")
        self.assertTrue(seen["pending"]["kas"])


class TestKiroFlowAbort(unittest.TestCase):
    def test_abort_cancels_at_the_gateway_then_removes_the_container(self):
        flow = login.KiroLoginFlow()
        flow._pending = _pending()
        podman = mock.Mock()
        with mock.patch.object(login.kas_login_api, "cancel", return_value=True) as cancel:
            self.assertTrue(flow.abort(podman))
        cancel.assert_called_once_with("http://ga-login-x:5476", "owner", "L1")
        podman.container_remove.assert_called_with("ga-login-x")
        self.assertIsNone(flow._pending)

    def test_abort_with_nothing_pending_is_a_no_op(self):
        flow = login.KiroLoginFlow()
        self.assertFalse(flow.abort(mock.Mock()))


class TestKasBundle(unittest.TestCase):
    def test_bundle_is_read_from_the_vault_directory_as_base64(self):
        flow = login.KiroLoginFlow()
        podman = mock.Mock()
        podman.container_exec.return_value = "YmFzZTY0\n"
        bundle = flow.kas_bundle(podman, _pending())
        self.assertEqual(bundle, "YmFzZTY0")
        command = podman.container_exec.call_args.args[1]
        self.assertIn("tar -C /home/kirocrew/.kiro/crew -c kas", command[2])
        self.assertIn("base64", command[2])


class _FakeRegistry:
    def __init__(self, crews):
        self._reg = {"crews": crews}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class TestPropagateCredential(unittest.TestCase):
    """A completed sign-in reaches the running crews of its profile, and only those."""

    def setUp(self):
        self.crews = {
            "k-default": {"status": "running", "container": "gs-k-default",
                          "acp_backend": "kiro", "acp_profile": "default"},
            "k-second": {"status": "running", "container": "gs-k-second",
                         "acp_backend": "kiro", "acp_profile": "default"},
            "k-work": {"status": "running", "container": "gs-k-work",
                       "acp_backend": "kiro", "acp_profile": "work"},
            "k-stopped": {"status": "stopped", "container": "gs-k-stopped",
                          "acp_backend": "kiro", "acp_profile": "default"},
            "c-default": {"status": "running", "container": "gs-c-default",
                          "acp_backend": "claude", "acp_profile": "default"},
        }
        self.store = mock.Mock()
        self.store.get.return_value = {"method": "builder-id", "payload": b"vault"}
        patches = [
            mock.patch.object(login, "registry", _FakeRegistry(self.crews)),
            mock.patch.object(login, "_cred_store", self.store),
            mock.patch.object(login, "check_route", mock.Mock()),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def test_completed_sign_in_reaches_running_crews_of_the_same_profile_only(self):
        injected = []
        failed = login._propagate_credential(
            mock.Mock(), "kiro", "default", lambda _pm, container: injected.append(container))
        self.assertEqual(failed, [])
        self.assertEqual(injected, ["gs-k-default", "gs-k-second"])

    def test_one_failing_crew_does_not_stop_the_rest(self):
        injected = []

        def inject(_pm, container):
            if container == "gs-k-default":
                raise RuntimeError("exec failed")
            injected.append(container)

        failed = login._propagate_credential(mock.Mock(), "kiro", "default", inject)
        self.assertEqual(failed, ["k-default"])
        self.assertEqual(injected, ["gs-k-second"])

    def test_profile_removed_before_injection_is_not_injected(self):
        self.store.get.return_value = None
        injected = []
        login._propagate_credential(
            mock.Mock(), "kiro", "default", lambda _pm, container: injected.append(container))
        self.assertEqual(injected, [])


class TestKiroLoginRouteGuards(unittest.TestCase):
    """The Kiro login POST guards refuse before any login container starts."""

    def setUp(self):
        self.flow = login.KiroLoginFlow()
        self.store = mock.Mock()
        self.store.get.return_value = None
        self.get_podman = mock.Mock(side_effect=RuntimeError("no podman in this test"))
        patches = [
            mock.patch.object(login, "KIRO_FLOW", self.flow),
            mock.patch.object(login, "_get_podman", self.get_podman),
            mock.patch.object(login, "_cred_store", self.store),
            mock.patch.object(login.cfg, "kiro_identity_provider", ""),
            mock.patch.object(login.cfg, "kiro_region", ""),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.client = TestClient(Starlette(routes=[
            Route("/login", login._handle_login_post, methods=["POST"]),
            Route("/login/kiro/builder-id", login._handle_login_kiro_builder_id_post, methods=["POST"]),
            Route("/login/kiro/identity-center", login._handle_login_kiro_identity_center_post,
                  methods=["POST"]),
        ]))

    def test_stored_kiro_credential_refuses_a_new_sign_in(self):
        self.store.get.return_value = {"method": "builder-id", "payload": b"vault"}
        response = self.client.post("/login")
        self.assertEqual(response.status_code, 409)
        self.assertIn("Already authenticated", response.text)
        self.get_podman.assert_not_called()

    def test_pending_flow_refuses_a_second_sign_in(self):
        self.flow._pending = {"container": "ga-login-x", "state": "waiting", "kas": True}
        response = self.client.post("/login/kiro/builder-id")
        self.assertEqual(response.status_code, 409)
        self.assertIn("already in progress", response.text)
        self.get_podman.assert_not_called()

    def test_identity_center_start_needs_a_start_url(self):
        response = self.client.post("/login/kiro/identity-center", json={"region": "us-east-1"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("start_url", response.json()["error"])
        self.get_podman.assert_not_called()

    def test_identity_center_start_needs_a_region(self):
        response = self.client.post("/login/kiro/identity-center",
                                    json={"start_url": "https://d-1.awsapps.com/start"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("region", response.json()["error"])
        self.get_podman.assert_not_called()


if __name__ == "__main__":
    unittest.main()
