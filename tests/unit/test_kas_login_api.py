"""The transport's client for a login container's KAS sign-in routes."""
import json
import unittest
from unittest import mock

import httpx2 as httpx
from starlette.applications import Starlette
from starlette.routing import Route
from starlette.testclient import TestClient

from transport import kas_login_api as api
from transport import login

BASE = "http://ga-login-test:5476"
COOKIE = "cookie-value"


def _with_handler(handler):
    """Route the client's requests to *handler* instead of the network."""
    def fake_client(base_url, cookie):
        return httpx.Client(
            base_url=base_url.rstrip("/"),
            cookies={"mc_token_5476": cookie},
            transport=httpx.MockTransport(handler),
        )
    return mock.patch.object(api, "_client", side_effect=fake_client)


class TestBeginDevice(unittest.TestCase):
    def test_builder_id_sends_provider_only(self):
        seen = {}

        def handler(request):
            seen["body"] = json.loads(request.content)
            seen["cookie"] = request.headers.get("cookie", "")
            return httpx.Response(200, json={
                "login_id": "L1", "user_code": "ABCD-EFGH",
                "verification_uri_complete": "https://example/auth?code=1",
                "expires_at": "2026-12-30T01:00:00+00:00",
            })

        with _with_handler(handler):
            result = api.begin_device(BASE, COOKIE, method="builder-id")
        self.assertEqual(seen["body"], {"provider": "builder_id"})
        self.assertIn("mc_token_5476=cookie-value", seen["cookie"])
        self.assertEqual(result["login_id"], "L1")

    def test_identity_center_sends_start_url_and_optional_region(self):
        seen = []

        def handler(request):
            seen.append(json.loads(request.content))
            return httpx.Response(200, json={
                "login_id": "L2", "user_code": "WXYZ",
                "verification_uri_complete": "https://example/auth",
            })

        with _with_handler(handler):
            api.begin_device(BASE, COOKIE, method="identity-center",
                             start_url="https://d-1.awsapps.com/start/#/", region="us-east-1")
            api.begin_device(BASE, COOKIE, method="identity-center",
                             start_url="https://d-1.awsapps.com/start/#/")
        self.assertEqual(seen[0], {"provider": "idc",
                                   "start_url": "https://d-1.awsapps.com/start/#/",
                                   "region": "us-east-1"})
        self.assertEqual(seen[1], {"provider": "idc",
                                   "start_url": "https://d-1.awsapps.com/start/#/"})

    def test_identity_center_without_start_url_is_refused_before_any_request(self):
        def handler(request):
            raise AssertionError("no request should be sent")

        with _with_handler(handler), self.assertRaises(api.KasLoginError) as ctx:
            api.begin_device(BASE, COOKIE, method="identity-center")
        self.assertEqual(ctx.exception.code, "missing_start_url")

    def test_unknown_method_is_refused(self):
        with self.assertRaises(api.KasLoginError) as ctx:
            api.begin_device(BASE, COOKIE, method="api-key")
        self.assertEqual(ctx.exception.code, "invalid_provider")

    def test_gateway_error_surfaces_message_and_status(self):
        def handler(request):
            return httpx.Response(400, json={"error": "Missing 'provider'.", "code": "invalid_provider"})

        with _with_handler(handler), self.assertRaises(api.KasLoginError) as ctx:
            api.begin_device(BASE, COOKIE, method="builder-id")
        self.assertEqual(ctx.exception.status, 400)
        self.assertIn("Missing", str(ctx.exception))

    def test_response_without_login_id_is_an_error(self):
        def handler(request):
            return httpx.Response(200, json={"user_code": "X"})

        with _with_handler(handler), self.assertRaises(api.KasLoginError):
            api.begin_device(BASE, COOKIE, method="builder-id")

    def test_unreachable_gateway_is_an_error_not_a_crash(self):
        def handler(request):
            raise httpx.ConnectError("refused", request=request)

        with _with_handler(handler), self.assertRaises(api.KasLoginError) as ctx:
            api.begin_device(BASE, COOKIE, method="builder-id")
        self.assertIn("unreachable", str(ctx.exception))


class TestPoll(unittest.TestCase):
    def test_returns_raw_status_and_sends_login_id(self):
        seen = {}

        def handler(request):
            seen["body"] = json.loads(request.content)
            return httpx.Response(200, json={"status": "pending"})

        with _with_handler(handler):
            result = api.poll(BASE, COOKIE, "L1")
        self.assertEqual(seen["body"], {"login_id": "L1"})
        self.assertEqual(result["status"], "pending")

    def test_profile_choice_is_sent_as_profile_arn(self):
        seen = {}

        def handler(request):
            seen["body"] = json.loads(request.content)
            return httpx.Response(200, json={"status": "authorized"})

        with _with_handler(handler):
            api.poll(BASE, COOKIE, "L1", profile_arn="arn:aws:codewhisperer:us-east-1:1:profile/x")
        self.assertEqual(seen["body"]["profile_arn"], "arn:aws:codewhisperer:us-east-1:1:profile/x")

    def test_choose_profile_passes_the_offered_profiles_through(self):
        offered = [{"arn": "arn:one"}, {"arn": "arn:two"}]

        def handler(request):
            return httpx.Response(200, json={"status": "choose_profile", "profiles": offered})

        with _with_handler(handler):
            result = api.poll(BASE, COOKIE, "L1")
        self.assertEqual(result["status"], "choose_profile")
        self.assertEqual(result["profiles"], offered)


class TestCancelAndStatus(unittest.TestCase):
    def test_cancel_reports_acknowledgement(self):
        def handler(request):
            return httpx.Response(200, json={"ok": True})

        with _with_handler(handler):
            self.assertTrue(api.cancel(BASE, COOKIE, "L1"))

    def test_status_reads_the_sign_in_state(self):
        def handler(request):
            self.assertEqual(request.method, "GET")
            return httpx.Response(200, json={"authenticated": True, "usable": True})

        with _with_handler(handler):
            state = api.status(BASE, COOKIE)
        self.assertTrue(state["usable"])


class TestStartUrlRule(unittest.TestCase):
    def test_awsapps_portal_is_accepted(self):
        self.assertIsNone(api.validate_start_url("https://d-9066080a50.awsapps.com/start/#/"))

    def test_classic_govcloud_portal_is_accepted(self):
        self.assertIsNone(api.validate_start_url("https://start.us-gov-home.awsapps.com/directory/example"))

    def test_govcloud_access_portal_is_accepted(self):
        self.assertIsNone(api.validate_start_url("https://d-9066080a50.portal.us-gov-west-1.app.aws/start"))

    def test_http_is_refused(self):
        self.assertIsNotNone(api.validate_start_url("http://d-9066080a50.awsapps.com/start"))

    def test_another_host_is_refused(self):
        self.assertIsNotNone(api.validate_start_url("https://sso.example.com/start"))

    def test_awsapps_as_a_label_is_refused(self):
        self.assertIsNotNone(api.validate_start_url("https://awsapps.com.example.com/start"))

    def test_awsapps_inside_a_name_is_refused(self):
        self.assertIsNotNone(api.validate_start_url("https://evilawsapps.com/start"))

    def test_userinfo_cannot_move_the_host(self):
        self.assertIsNotNone(api.validate_start_url("https://d-1.awsapps.com@example.com/start"))

    def test_commercial_access_portal_is_refused_until_decided(self):
        self.assertIsNotNone(api.validate_start_url("https://d-9066080a50.portal.us-east-1.app.aws/start"))

    def test_empty_or_non_string_is_refused(self):
        for value in ("", None, 42):
            self.assertIsNotNone(api.validate_start_url(value))

    def test_begin_device_refuses_a_bad_start_url_before_any_request(self):
        def handler(request):
            raise AssertionError("no request should be sent")

        with _with_handler(handler), self.assertRaises(api.KasLoginError) as ctx:
            api.begin_device(BASE, COOKIE, method="identity-center", start_url="http://d-1.awsapps.com/start")
        self.assertEqual(ctx.exception.code, "invalid_start_url")


class TestStartUrlRefusedBeforeAnyContainer(unittest.TestCase):
    def setUp(self):
        self.flow = login.KiroLoginFlow()
        self.get_podman = mock.Mock(side_effect=RuntimeError("no podman in this test"))
        patches = [
            mock.patch.object(login, "KIRO_FLOW", self.flow),
            mock.patch.object(login, "_get_podman", self.get_podman),
            mock.patch.object(login, "_cred_store", mock.Mock(get=mock.Mock(return_value=None))),
            mock.patch.object(login.cfg, "kiro_identity_provider", ""),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.client = TestClient(Starlette(routes=[
            Route("/login", login._handle_login_post, methods=["POST"]),
            Route("/login/kiro/identity-center", login._handle_login_kiro_identity_center_post,
                  methods=["POST"]),
        ]))

    def _assert_refused(self, response):
        self.assertEqual(response.status_code, 400)
        self.assertIn("https", response.json()["error"])
        self.get_podman.assert_not_called()
        self.assertIsNone(self.flow._pending)

    def test_identity_center_route_refuses_an_http_start_url(self):
        response = self.client.post("/login/kiro/identity-center",
                                    json={"start_url": "http://d-1.awsapps.com/start", "region": "us-east-1"})
        self._assert_refused(response)

    def test_identity_center_route_refuses_another_host(self):
        response = self.client.post("/login/kiro/identity-center",
                                    json={"start_url": "https://sso.example.com/start", "region": "us-east-1"})
        self._assert_refused(response)

    def test_bad_configured_start_url_is_refused_on_the_identity_center_route(self):
        with mock.patch.object(login.cfg, "kiro_identity_provider", "https://sso.example.com/start"):
            response = self.client.post("/login/kiro/identity-center", json={"region": "us-east-1"})
        self._assert_refused(response)

    def test_bad_configured_start_url_is_refused_on_the_bare_login_route(self):
        with mock.patch.object(login.cfg, "kiro_identity_provider", "http://d-1.awsapps.com/start"):
            response = self.client.post("/login")
        self._assert_refused(response)

    def test_refusal_names_the_rule_and_does_not_echo_credentials(self):
        # TRN-447 scenario: a refused start URL with credentials gets the rule back, not the URL.
        url = "https://user:secret@example.com/start"
        response = self.client.post("/login/kiro/identity-center",
                                    json={"start_url": url, "region": "us-east-1"})
        self._assert_refused(response)
        self.assertEqual(response.json()["error"], api.START_URL_RULE)
        self.assertNotIn("secret", response.text)
        self.assertNotIn("example.com", response.text)

        with mock.patch.object(login.cfg, "kiro_identity_provider", url):
            response = self.client.post("/login")
        self._assert_refused(response)
        self.assertNotIn("secret", response.text)

    def test_a_valid_start_url_passes_the_check(self):
        response = self.client.post("/login/kiro/identity-center",
                                    json={"start_url": "https://d-1.awsapps.com/start", "region": "us-east-1"})
        # The check passed. The handler then reached the podman step, which raises in this test.
        self.assertEqual(response.status_code, 500)
        self.get_podman.assert_called_once()


if __name__ == "__main__":
    unittest.main()
