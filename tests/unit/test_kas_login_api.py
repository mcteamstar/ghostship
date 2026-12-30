"""The transport's client for a login container's KAS sign-in routes."""
import json
import unittest
from unittest import mock

import httpx2 as httpx

from transport import kas_login_api as api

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


if __name__ == "__main__":
    unittest.main()
