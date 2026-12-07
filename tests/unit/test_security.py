"""Unit tests for transport/security.py — security primitives.

Covers:
- ``TestHashPassword``           — hash_password / verify_password round-trips
- ``TestThrottle``               — lockout, window expiry, reset on success
- ``TestSessionStore``           — issue / validate / revoke with time control
- ``TestValidateStr``            — bounds and pattern validation
- ``TestSecretRedactionFilter``  — exception safety in filter()
"""

from __future__ import annotations

import logging
import time
import unittest

try:
    import security as _security
except ModuleNotFoundError:
    from transport import security as _security


# ── TestHashPassword ──────────────────────────────────────────────────────────


class TestHashPassword(unittest.TestCase):
    """hash_password / verify_password round-trip."""

    def test_correct_password_verifies(self):
        stored = _security.hash_password("correct-horse-battery-staple")
        self.assertTrue(_security.verify_password("correct-horse-battery-staple", stored))

    def test_wrong_password_rejected(self):
        stored = _security.hash_password("correct-horse-battery-staple")
        self.assertFalse(_security.verify_password("wrong-password", stored))

    def test_empty_password_raises(self):
        with self.assertRaises((ValueError, Exception)):
            _security.hash_password("")

    def test_two_hashes_of_same_password_differ(self):
        # Salt should make them distinct.
        h1 = _security.hash_password("same-password")
        h2 = _security.hash_password("same-password")
        self.assertNotEqual(h1, h2)

    def test_verify_empty_password_returns_false(self):
        stored = _security.hash_password("a-real-password")
        self.assertFalse(_security.verify_password("", stored))

    def test_verify_empty_stored_returns_false(self):
        self.assertFalse(_security.verify_password("a-password", ""))

    def test_verify_scrypt_oserror_returns_false(self):
        """scrypt raising OSError (e.g. OpenSSL unavailable) returns False without raising."""
        import hashlib
        from unittest.mock import patch
        stored = (
            "scrypt$32768$8$1$"
            + "00" * 16  # salt_hex (16 bytes = 32 hex chars)
            + "$"
            + "00" * 32  # dk_hex (32 bytes = 64 hex chars)
        )
        with patch.object(hashlib, "scrypt", side_effect=OSError("test")):
            result = _security.verify_password("password", stored)
        self.assertFalse(result)

    def test_verify_scrypt_overflowerror_returns_false(self):
        """scrypt raising OverflowError (e.g. extreme parameters) returns False without raising."""
        import hashlib
        from unittest.mock import patch
        stored = (
            "scrypt$32768$8$1$"
            + "00" * 16
            + "$"
            + "00" * 32
        )
        with patch.object(hashlib, "scrypt", side_effect=OverflowError("test")):
            result = _security.verify_password("password", stored)
        self.assertFalse(result)


# ── TestThrottle ──────────────────────────────────────────────────────────────


class TestThrottle(unittest.TestCase):
    """Sliding-window brute-force throttle."""

    def _throttle(self, max_failures=3, window_secs=300.0):
        return _security.Throttle(max_failures=max_failures, window_secs=window_secs)

    def test_not_locked_initially(self):
        t = self._throttle()
        self.assertFalse(t.is_locked("user", "1.2.3.4"))

    def test_locked_after_max_failures(self):
        t = self._throttle(max_failures=3)
        now = time.time()
        t.record_failure("user", "1.2.3.4", now=now)
        t.record_failure("user", "1.2.3.4", now=now + 1)
        t.record_failure("user", "1.2.3.4", now=now + 2)
        self.assertTrue(t.is_locked("user", "1.2.3.4", now=now + 3))

    def test_not_locked_below_max_failures(self):
        t = self._throttle(max_failures=3)
        now = time.time()
        t.record_failure("user", "1.2.3.4", now=now)
        t.record_failure("user", "1.2.3.4", now=now + 1)
        self.assertFalse(t.is_locked("user", "1.2.3.4", now=now + 2))

    def test_unlocked_after_window_expiry(self):
        t = self._throttle(max_failures=3, window_secs=10.0)
        base = 1_000_000.0
        t.record_failure("user", "1.2.3.4", now=base)
        t.record_failure("user", "1.2.3.4", now=base + 1)
        t.record_failure("user", "1.2.3.4", now=base + 2)
        # Locked within window
        self.assertTrue(t.is_locked("user", "1.2.3.4", now=base + 5))
        # Unlocked after window expires
        self.assertFalse(t.is_locked("user", "1.2.3.4", now=base + 15))

    def test_reset_on_record_success(self):
        t = self._throttle(max_failures=3)
        now = time.time()
        t.record_failure("user", "1.2.3.4", now=now)
        t.record_failure("user", "1.2.3.4", now=now + 1)
        t.record_failure("user", "1.2.3.4", now=now + 2)
        # Locked
        self.assertTrue(t.is_locked("user", "1.2.3.4", now=now + 3))
        # Reset on success
        t.record_success("user", "1.2.3.4")
        self.assertFalse(t.is_locked("user", "1.2.3.4", now=now + 4))

    def test_different_sources_are_independent(self):
        t = self._throttle(max_failures=2)
        now = time.time()
        t.record_failure("user", "source-a", now=now)
        t.record_failure("user", "source-a", now=now + 1)
        # source-a is locked; source-b is clean
        self.assertTrue(t.is_locked("user", "source-a", now=now + 2))
        self.assertFalse(t.is_locked("user", "source-b", now=now + 2))


# ── TestSessionStore ──────────────────────────────────────────────────────────


class TestSessionStore(unittest.TestCase):
    """Bounded, revocable session store — time control via explicit now arg."""

    def _store(self, lifetime_secs=3600.0):
        return _security.SessionStore(lifetime_secs=lifetime_secs)

    def test_issue_then_validate_succeeds(self):
        store = self._store()
        base = 1_000_000.0
        token = store.issue(now=base)
        self.assertTrue(store.validate(token, now=base + 1))

    def test_expired_token_rejected(self):
        store = self._store(lifetime_secs=100.0)
        base = 1_000_000.0
        token = store.issue(now=base)
        # Validate just after expiry
        self.assertFalse(store.validate(token, now=base + 101))

    def test_revoked_token_rejected_immediately(self):
        store = self._store(lifetime_secs=3600.0)
        base = 1_000_000.0
        token = store.issue(now=base)
        # Valid before revocation
        self.assertTrue(store.validate(token, now=base + 1))
        store.revoke(token)
        # Invalid immediately after revocation (well within lifetime)
        self.assertFalse(store.validate(token, now=base + 2))

    def test_unknown_token_rejected(self):
        store = self._store()
        self.assertFalse(store.validate("not-a-real-token"))

    def test_two_tokens_are_distinct(self):
        store = self._store()
        t1 = store.issue()
        t2 = store.issue()
        self.assertNotEqual(t1, t2)

    def test_revoked_token_not_revalidated_after_revocation(self):
        store = self._store(lifetime_secs=3600.0)
        base = 1_000_000.0
        token = store.issue(now=base)
        store.revoke(token)
        self.assertFalse(store.validate(token, now=base + 10))
        self.assertFalse(store.validate(token, now=base + 20))


# ── TestValidateStr ───────────────────────────────────────────────────────────


class TestValidateStr(unittest.TestCase):
    """Input validation — length bounds and pattern checks."""

    def test_valid_input_passes_through(self):
        result = _security.validate_str("hello", max_len=10)
        self.assertEqual(result, "hello")

    def test_too_long_raises_value_error(self):
        with self.assertRaises(ValueError):
            _security.validate_str("a" * 257, max_len=256)

    def test_exactly_max_len_passes(self):
        _security.validate_str("a" * 256, max_len=256)

    def test_disallowed_chars_raises_value_error(self):
        import re
        pattern = re.compile(r"^[a-z]+$")
        with self.assertRaises(ValueError):
            _security.validate_str("UPPER", pattern=pattern)

    def test_pattern_match_passes(self):
        import re
        pattern = re.compile(r"^[a-z]+$")
        result = _security.validate_str("lower", pattern=pattern)
        self.assertEqual(result, "lower")

    def test_min_len_too_short_raises(self):
        with self.assertRaises(ValueError):
            _security.validate_str("", min_len=1)

    def test_non_string_raises(self):
        with self.assertRaises(ValueError):
            _security.validate_str(123, max_len=10)  # type: ignore[arg-type]


# ── TestSecretRedactionFilter ─────────────────────────────────────────────────


class TestSecretRedactionFilter(unittest.TestCase):
    """SecretRedactionFilter must not crash even on pathological records."""

    def _make_record(self, msg, args=None):
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="",
            lineno=0,
            msg=msg,
            args=args or (),
            exc_info=None,
        )
        return record

    def test_filter_returns_true(self):
        filt = _security.SecretRedactionFilter()
        record = self._make_record("some message")
        result = filt.filter(record)
        self.assertTrue(result)

    def test_exception_in_redaction_returns_original_message(self):
        """A record whose msg is not a string should not crash the filter."""
        filt = _security.SecretRedactionFilter()
        # Pass a non-string msg — the filter must still return True (not crash).
        record = self._make_record(42)
        result = filt.filter(record)
        self.assertTrue(result)

    def test_secret_is_redacted_in_message(self):
        secret = "supersecret_value_32chars_padding"
        _security.register_secret(secret)
        try:
            filt = _security.SecretRedactionFilter()
            record = self._make_record(f"the secret is {secret} here")
            filt.filter(record)
            self.assertNotIn(secret, str(record.msg))
            self.assertIn(_security.REDACTION_MARKER, str(record.msg))
        finally:
            _security.deregister_secret(secret)

    def test_filter_with_none_exc_info(self):
        filt = _security.SecretRedactionFilter()
        record = self._make_record("normal message")
        record.exc_info = None
        result = filt.filter(record)
        self.assertTrue(result)


# ── TRN-391 1.3: secret resolution, redaction installation, audit events ─────


import io
import os
import tempfile


class TestGetSecret(unittest.TestCase):
    """get_secret resolution order: managed file → environment → default."""

    def _cleanup(self, *values):
        self.addCleanup(lambda: [
            _security.deregister_secret(value) for value in values if value
        ])

    def test_managed_file_takes_precedence_over_env(self):
        file_value = "trn391-file-managed-value"
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "secret")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(file_value + "\n")
            env = {"TRN391_TEST_SECRET": "trn391-env-value"}
            with patch.dict(os.environ, env, clear=True):
                with self.assertNoLogs("transport.security", level="WARNING"):
                    value = _security.get_secret(
                        "trn391-test", secret_file=path, env_var="TRN391_TEST_SECRET"
                    )
        self._cleanup(file_value, env["TRN391_TEST_SECRET"])
        self.assertEqual(value, file_value)

    def test_missing_file_falls_back_to_env_with_deprecation_warning(self):
        env_value = "trn391-env-fallback-value"
        env = {"TRN391_TEST_SECRET": env_value}
        with tempfile.TemporaryDirectory() as tmp:
            missing = os.path.join(tmp, "does-not-exist")
            with patch.dict(os.environ, env, clear=True):
                with self.assertLogs("transport.security", level="WARNING") as captured:
                    value = _security.get_secret(
                        "trn391-test", secret_file=missing, env_var="TRN391_TEST_SECRET"
                    )
        self._cleanup(env_value)
        self.assertEqual(value, env_value)
        self.assertIn("DEPRECATED", captured.output[0])

    def test_unreadable_secret_file_falls_back_to_env(self):
        """A read error on an existing secret file follows the same documented
        fallback as a missing file. The OSError is raised at read time on a
        regular file so the code actually reaches Path.read_text."""
        env_value = "trn391-env-after-read-error"
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "secret")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("trn391-unreadable-value\n")
            with patch.dict(os.environ, {"TRN391_TEST_SECRET": env_value}, clear=True):
                with patch("pathlib.Path.read_text", side_effect=OSError("permission denied")):
                    value = _security.get_secret(
                        "trn391-test", secret_file=path, env_var="TRN391_TEST_SECRET"
                    )
        self._cleanup(env_value)
        self.assertEqual(value, env_value)

    def test_empty_secret_file_falls_through_to_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "secret")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("   \n")
            with patch.dict(os.environ, {}, clear=True):
                value = _security.get_secret(
                    "trn391-test", secret_file=path, default="trn391-default"
                )
        self.assertEqual(value, "trn391-default")

    def test_default_when_nothing_configured(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = os.path.join(tmp, "nope")
            with patch.dict(os.environ, {}, clear=True):
                value = _security.get_secret(
                    "trn391-test", secret_file=missing, default=""
                )
        self.assertEqual(value, "")


class TestInstallRedactionFilter(unittest.TestCase):
    """install_redaction_filter attaches to the logger and its current
    handlers so subsequently emitted records are redacted."""

    def test_installed_filter_redacts_emitted_records(self):
        secret = "trn391-installed-redaction-secret"
        logger = logging.getLogger("trn391.install-redaction")
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        _security.register_secret(secret)
        try:
            _security.install_redaction_filter(logger)
            logger.info("leaking %s through the record", secret)
            output = stream.getvalue()
        finally:
            _security.deregister_secret(secret)
            logger.removeHandler(handler)
        self.assertIn(_security.REDACTION_MARKER, output)
        self.assertNotIn(secret, output)

    def test_filter_attached_to_current_handlers(self):
        logger = logging.getLogger("trn391.handler-attachment")
        handler = logging.StreamHandler(io.StringIO())
        logger.addHandler(handler)
        try:
            _security.install_redaction_filter(logger)
            self.assertIsInstance(handler.filters[0] if handler.filters else None,
                                  _security.SecretRedactionFilter)
        finally:
            logger.removeHandler(handler)


class TestAuditAuthEvent(unittest.TestCase):
    """audit_auth_event emits outcome/source/timestamp fields and never
    writes credential material into the audit line."""

    def test_event_fields_without_credentials(self):
        emitted = []
        event = _security.audit_auth_event(
            action="api_request", outcome="denied", account=None,
            source="198.51.100.23", emit=emitted.append,
        )
        self.assertEqual(event["kind"], "auth_audit")
        self.assertEqual(event["action"], "api_request")
        self.assertEqual(event["outcome"], "denied")
        self.assertEqual(event["source"], "198.51.100.23")
        self.assertRegex(event["ts"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
        self.assertEqual(len(emitted), 1)
        line = emitted[0]
        for field in ("action=api_request", "outcome=denied", "source=198.51.100.23", "ts="):
            self.assertIn(field, line)

    def test_registered_secret_in_account_is_redacted_from_the_line(self):
        secret = "trn391-audit-redaction-secret"
        emitted = []
        _security.register_secret(secret)
        try:
            event = _security.audit_auth_event(
                action="login", outcome="failed", account=secret,
                source="198.51.100.24", emit=emitted.append,
            )
        finally:
            _security.deregister_secret(secret)
        self.assertEqual(len(emitted), 1)
        self.assertNotIn(secret, emitted[0])
        self.assertIn(_security.REDACTION_MARKER, emitted[0])
        self.assertEqual(event["account"], _security.REDACTION_MARKER)
        self.assertNotIn(secret, repr(event))


# ─────────────────────────────────────────────────────────────────────────────
# T4 — TestCspNonce, TestNeedsRehash, TestOutputEncoding  (TRN-292)
# ─────────────────────────────────────────────────────────────────────────────

import re
from unittest.mock import patch
from urllib.parse import unquote


class TestCspNonce(unittest.TestCase):
    """generate_csp_nonce: length, charset, uniqueness, return type (N1–N4)."""

    def _nonce(self) -> str:
        return _security.generate_csp_nonce()

    # ── N1 — length ≥ 16 chars ────────────────────────────────────────────

    def test_n1_length_at_least_16(self):
        """N1: nonce is at least 16 characters long."""
        self.assertGreaterEqual(len(self._nonce()), 16)

    # ── N2 — charset is URL-safe base64 only ─────────────────────────────

    def test_n2_charset_url_safe_base64(self):
        """N2: only [A-Za-z0-9_-] — no padding '=' and no '+' or '/'."""
        nonce = self._nonce()
        self.assertTrue(
            re.fullmatch(r"[A-Za-z0-9_\-]+", nonce),
            f"Nonce contains unexpected characters: {nonce!r}",
        )

    # ── N3 — uniqueness: 100 calls all distinct ───────────────────────────

    def test_n3_uniqueness_100_calls(self):
        """N3: 100 calls produce 100 distinct nonces."""
        nonces = [self._nonce() for _ in range(100)]
        self.assertEqual(len(set(nonces)), 100)

    # ── N4 — return type is str ───────────────────────────────────────────

    def test_n4_return_type_is_str(self):
        """N4: return type is str."""
        self.assertIsInstance(self._nonce(), str)


class TestNeedsRehash(unittest.TestCase):
    """needs_rehash: argon2 available/unavailable and stored hash prefixes (R1–R5)."""

    # ── R1 — argon2 available + argon2 stored → False ────────────────────

    def test_r1_argon2_available_argon2_stored_false(self):
        """R1: argon2 available + $argon2 stored → needs_rehash is False."""
        with patch.object(_security, "_argon2_available", return_value=True):
            result = _security.needs_rehash("$argon2id$v=19$m=65536,t=3,p=4$salt$hash")
        self.assertFalse(result)

    # ── R2 — argon2 available + scrypt stored → True ─────────────────────

    def test_r2_argon2_available_scrypt_stored_true(self):
        """R2: argon2 available + scrypt stored → needs_rehash is True (upgrade candidate)."""
        with patch.object(_security, "_argon2_available", return_value=True):
            result = _security.needs_rehash("scrypt$32768$8$1$aabbcc$ddeeff")
        self.assertTrue(result)

    # ── R3 — argon2 available + bcrypt stored → True ─────────────────────

    def test_r3_argon2_available_bcrypt_stored_true(self):
        """R3: argon2 available + bcrypt stored → needs_rehash is True."""
        with patch.object(_security, "_argon2_available", return_value=True):
            result = _security.needs_rehash("$2b$12$somebcrypthash")
        self.assertTrue(result)

    # ── R4 — no argon2 + scrypt stored → False ───────────────────────────

    def test_r4_no_argon2_scrypt_stored_false(self):
        """R4: argon2 unavailable + scrypt stored → needs_rehash is False."""
        with patch.object(_security, "_argon2_available", return_value=False):
            result = _security.needs_rehash("scrypt$32768$8$1$aabbcc$ddeeff")
        self.assertFalse(result)

    # ── R5 — no argon2 + plaintext stored → True ─────────────────────────

    def test_r5_no_argon2_plaintext_stored_true(self):
        """R5: argon2 unavailable + plaintext (no prefix) → needs_rehash is True."""
        with patch.object(_security, "_argon2_available", return_value=False):
            result = _security.needs_rehash("plaintextpassword")
        self.assertTrue(result)


class TestOutputEncoding(unittest.TestCase):
    """encode_html_text, encode_html_attr, encode_url_component (E1–E5)."""

    # ── E1 — encode_html_text escapes <>&  but not quotes ────────────────

    def test_e1_html_text_escapes_lt_gt_amp(self):
        """E1: <, >, & are escaped; ' and \" are not."""
        result = _security.encode_html_text('<script>alert("x&y")</script>')
        self.assertIn("&lt;", result)
        self.assertIn("&gt;", result)
        self.assertIn("&amp;", result)
        # Quotes must NOT be escaped in a text context.
        self.assertNotIn("&quot;", result)
        self.assertNotIn("&#x27;", result)

    # ── E2 — encode_html_attr escapes <>&" ────────────────────────────────

    def test_e2_html_attr_escapes_lt_gt_amp_quot(self):
        """E2: <, >, &, and \" are all escaped in an attribute context."""
        result = _security.encode_html_attr('<a href="x&y">')
        self.assertIn("&lt;", result)
        self.assertIn("&gt;", result)
        self.assertIn("&amp;", result)
        self.assertIn("&quot;", result)

    # ── E3 — encode_url_component encodes spaces and slashes ─────────────

    def test_e3_url_component_encodes_space_and_slash(self):
        """E3: space → %20, / → %2F."""
        result = _security.encode_url_component("hello world/path")
        self.assertIn("%20", result)
        self.assertIn("%2F", result)

    # ── E4 — encode_url_component round-trips via urllib.parse.unquote ───

    def test_e4_url_component_roundtrip(self):
        """E4: unquote(encode(x)) == x."""
        original = "hello world/path?q=1&r=2"
        encoded = _security.encode_url_component(original)
        self.assertEqual(unquote(encoded), original)

    # ── E5 — encode_html_text passes safe ASCII through unchanged ─────────

    def test_e5_html_text_safe_ascii_unchanged(self):
        """E5: safe ASCII (no HTML-special chars) passes through unchanged."""
        safe = "Hello, World! This is fine 123."
        result = _security.encode_html_text(safe)
        self.assertEqual(result, safe)


class TestRateLimiterCapacity(unittest.TestCase):
    """Finite, synchronized caller-bucket capacity for RateLimiter."""

    def test_expired_bucket_from_another_caller_is_reclaimed(self):
        limiter = _security.RateLimiter(
            max_requests=2, window_secs=10.0, max_keys=1
        )
        self.assertTrue(limiter.record("old-caller", now=0.0))
        self.assertTrue(limiter.record("new-caller", now=10.0))
        self.assertNotIn("old-caller", limiter._hits)
        self.assertEqual(set(limiter._hits), {"new-caller"})

    def test_capacity_preserves_active_buckets(self):
        limiter = _security.RateLimiter(
            max_requests=3, window_secs=10.0, max_keys=1
        )
        self.assertTrue(limiter.record("active", now=1.0))
        self.assertFalse(limiter.record("unseen", now=2.0))
        self.assertIn("active", limiter._hits)
        self.assertTrue(limiter.record("active", now=3.0))

    def test_concurrent_admissions_never_exceed_capacity(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        capacity = 3
        callers = 12
        barrier = Barrier(callers)
        limiter = _security.RateLimiter(
            max_requests=10, window_secs=60.0, max_keys=capacity
        )

        def admit(index):
            barrier.wait()
            return limiter.record(f"caller-{index}", now=1.0)

        with ThreadPoolExecutor(max_workers=callers) as pool:
            admitted = list(pool.map(admit, range(callers)))

        self.assertEqual(sum(admitted), capacity)
        self.assertEqual(len(limiter._hits), capacity)


if __name__ == "__main__":
    unittest.main()


def test_failed_auth_capacity_expires_inactive_sources():
    from transport.security import Throttle

    throttle = Throttle(max_failures=1, window_secs=10, max_keys=2)
    throttle.record_failure("bearer", "first", now=0)
    throttle.record_failure("bearer", "second", now=1)
    assert throttle.is_locked("bearer", "third", now=2)
    throttle.record_failure("bearer", "third", now=2)
    assert len(throttle._fails) == 2
    assert throttle.is_locked("bearer", "first", now=2)
    assert not throttle.is_locked("bearer", "third", now=10)
    assert throttle.is_locked("bearer", "second", now=10)


def test_concurrent_failed_auth_remains_bounded_and_success_resets():
    from concurrent.futures import ThreadPoolExecutor
    from transport.security import Throttle

    throttle = Throttle(max_failures=2, max_keys=3)
    with ThreadPoolExecutor() as pool:
        list(pool.map(lambda n: throttle.record_failure("dashboard", str(n), now=1),
                      [0] * 20 + list(range(1, 20))))
    assert len(throttle._fails) == 3
    assert all(len(stamps) <= 2 for stamps in throttle._fails.values())
    assert throttle.is_locked("dashboard", "0", now=1)
    throttle.record_success("dashboard", "0")
    assert not throttle.is_locked("dashboard", "0", now=1)
