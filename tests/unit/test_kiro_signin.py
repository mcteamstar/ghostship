"""Unit tests for transport/kiro_signin.py — the transport-side Kiro sign-in checks (KAS)."""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import transport.kiro_signin as ks
import transport.lifecycle as lc


class _FakeRegistry:
    def __init__(self, crews: dict):
        self._reg = {"crews": crews}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeStore:
    def __init__(self, cred):
        self.cred = cred

    def get(self, backend, profile="default"):
        return self.cred


_SIGNED_IN = {"authenticated": True, "usable": True, "profile": None}


class _Base(unittest.TestCase):
    def setUp(self):
        self.crews = {"k1": {"container": "gs-k1", "acp_backend": "kiro", "acp_profile": "default"}}
        self.store = _FakeStore({"method": "builder-id", "payload": "x"})
        self.status = dict(_SIGNED_IN)
        self.api_calls = []

        def fake_api(crew, method, path, **kw):
            self.api_calls.append((method, path))
            if isinstance(self.status, Exception):
                raise self.status
            return self.status

        for name, value in (
            ("registry", _FakeRegistry(self.crews)),
            ("_cred_store", self.store),
            ("_crew_api", fake_api),
        ):
            p = patch.object(lc, name, value)
            p.start()
            self.addCleanup(p.stop)

    def crew(self):
        return dict(self.crews["k1"])


class TestEvaluate(_Base):
    def test_ok_when_gateway_reports_usable_sign_in(self):
        state = ks.evaluate("k1", self.crew())
        self.assertIs(state["ok"], True)
        self.assertEqual(self.api_calls, [("GET", "/api/kas-login")])

    def test_stored_but_expired_sign_in_is_blocked(self):
        self.status = {"authenticated": True, "usable": False, "profile": None}
        state = ks.evaluate("k1", self.crew())
        self.assertIs(state["ok"], False)
        self.assertIn("expired", state["reason"])

    def test_gateway_reports_no_sign_in_is_blocked(self):
        self.status = {"authenticated": False, "usable": False, "profile": None}
        state = ks.evaluate("k1", self.crew())
        self.assertIs(state["ok"], False)
        self.assertIn("no Kiro sign-in", state["reason"])

    def test_identity_center_without_profile_is_blocked(self):
        self.store.cred = {"method": "identity-center", "payload": "x"}
        self.status = {"authenticated": True, "usable": True, "profile": None}
        state = ks.evaluate("k1", self.crew())
        self.assertIs(state["ok"], False)
        self.assertIn("no Kiro profile", state["reason"])

    def test_identity_center_with_profile_is_ok(self):
        self.store.cred = {"method": "identity-center", "payload": "x"}
        self.status = {"authenticated": True, "usable": True, "profile": {"arn": "arn:x"}}
        self.assertIs(ks.evaluate("k1", self.crew())["ok"], True)

    def test_api_key_credential_needs_no_gateway_call(self):
        self.store.cred = {"method": "api-key", "payload": "k"}
        state = ks.evaluate("k1", self.crew())
        self.assertIs(state["ok"], True)
        self.assertEqual(self.api_calls, [])

    def test_missing_credential_is_blocked_without_asking_the_gateway(self):
        self.store.cred = None
        state = ks.evaluate("k1", self.crew())
        self.assertIs(state["ok"], False)
        self.assertEqual(self.api_calls, [])

    def test_unreachable_gateway_is_unknown_not_signed_out(self):
        self.status = RuntimeError("connection refused")
        state = ks.evaluate("k1", self.crew())
        self.assertIsNone(state["ok"])

    def test_unexpected_status_payload_is_unknown(self):
        self.status = ["not", "an", "object"]
        self.assertIsNone(ks.evaluate("k1", self.crew())["ok"])


class TestDispatchGuard(_Base):
    def test_unknown_state_proceeds_without_probe(self):
        self.assertIsNone(ks.dispatch_guard("k1", self.crew()))
        self.assertEqual(self.api_calls, [])

    def test_non_kiro_crew_ignored(self):
        crew = dict(self.crew(), acp_backend="claude")
        self.assertIsNone(ks.dispatch_guard("k1", crew))

    def test_fresh_signed_out_record_refuses(self):
        self.crews["k1"]["kiro_signin"] = {
            "ok": False, "reason": "the crew holds no Kiro sign-in",
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }
        denied = ks.dispatch_guard("k1", self.crew())
        self.assertEqual(denied["error"], "not_authenticated")
        self.assertEqual(self.api_calls, [])

    def test_stale_signed_out_record_rechecked_and_recovers(self):
        self.crews["k1"]["kiro_signin"] = {
            "ok": False, "reason": "old",
            "checked_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
        }
        self.assertIsNone(ks.dispatch_guard("k1", self.crew()))
        self.assertEqual(self.api_calls, [("GET", "/api/kas-login")])
        self.assertIs(self.crews["k1"]["kiro_signin"]["ok"], True)

    def test_stale_negative_replaced_even_when_probe_is_inconclusive(self):
        self.crews["k1"]["kiro_signin"] = {
            "ok": False, "reason": "old",
            "checked_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
        }
        self.status = RuntimeError("gateway busy")
        self.assertIsNone(ks.dispatch_guard("k1", self.crew()))
        self.assertIsNone(self.crews["k1"]["kiro_signin"]["ok"])

    def test_clear_removes_record(self):
        self.crews["k1"]["kiro_signin"] = {"ok": False, "reason": "x", "checked_at": "2026-01-01T00:00:00+00:00"}
        ks.clear("k1")
        self.assertNotIn("kiro_signin", self.crews["k1"])


class TestExplainFailure(_Base):
    MARKER = "No profile selected"

    def test_confirmed_signin_failure_rewritten(self):
        self.status = {"authenticated": True, "usable": False, "profile": None}
        out = ks.explain_failure("k1", self.crew(), self.MARKER)
        self.assertEqual(out["error_code"], "not_authenticated")
        self.assertEqual(out["upstream_error"], self.MARKER)
        self.assertEqual(out["login_command"], ks.LOGIN_COMMAND)

    def test_marker_but_signin_usable_leaves_error(self):
        self.assertIsNone(ks.explain_failure("k1", self.crew(), self.MARKER))

    def test_unrelated_error_never_probes(self):
        self.assertIsNone(ks.explain_failure("k1", self.crew(), "disk full"))
        self.assertEqual(self.api_calls, [])

    def test_list_view_uses_recorded_state_only(self):
        self.assertIsNone(ks.explain_failure("k1", self.crew(), self.MARKER, probe=False))
        self.assertEqual(self.api_calls, [])


class TestDispatchFromSignInStatus(_Base):
    """A gateway status response decides dispatch through the recorded sign-in state."""

    def _record_status(self, usable: bool) -> None:
        self.status = {"authenticated": True, "usable": usable, "profile": None}
        ks.record("k1", ks.evaluate("k1", self.crew()))

    def test_unusable_status_blocks_dispatch_with_not_authenticated(self):
        self._record_status(usable=False)
        denied = ks.dispatch_guard("k1", self.crew())
        self.assertEqual(denied["error"], "not_authenticated")
        self.assertIs(self.crews["k1"]["kiro_signin"]["ok"], False)

    def test_usable_status_lets_dispatch_through(self):
        self._record_status(usable=True)
        self.assertIsNone(ks.dispatch_guard("k1", self.crew()))
        self.assertIs(self.crews["k1"]["kiro_signin"]["ok"], True)


if __name__ == "__main__":
    unittest.main()
