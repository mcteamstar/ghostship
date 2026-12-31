"""Unit tests for transport/auth.py — ASGI authentication and rate-limit middleware.

Covers every public class and helper in ``transport.auth``:
- ``_parse_bearer_token``
- ``_parse_rate_limit_var``
- ``_build_rate_limiters``
- ``_request_source``
- ``TransportSecretMiddleware``
- ``RateLimitMiddleware``
- ``BearerAuthMiddleware`` (pass-through, rejection, and route dispatch)
- ``SecurityHeadersMiddleware``

Design (see openspec/changes/trn-248-test-auth/design.md): each middleware is
constructed in isolation and invoked by passing minimal ASGI ``scope`` dicts to
``__call__`` directly — no Starlette ``TestClient`` and no live server. ``send``
is a coroutine that appends ASGI messages to a list; ``receive`` returns a
minimal body event. No network I/O is performed and no production code changes
are made.
"""

from __future__ import annotations

import asyncio
import hmac
import os
import unittest
import unittest.mock


# ── Shared ASGI helpers ───────────────────────────────────────────────────────

def _make_scope(method, path, headers=None, scope_type="http", client=("127.0.0.1", 55555), scheme="http"):
    """Return a minimal ASGI scope dict.

    ``headers`` is an optional dict of ``{str_name: str_value}``; it is encoded
    into the ASGI ``(bytes, bytes)`` header-list form. Header names are
    lower-cased, as a real ASGI server delivers them.
    """
    raw_headers = []
    if headers:
        for name, value in headers.items():
            raw_headers.append((name.lower().encode("latin-1"), value.encode("latin-1")))
    scope = {
        "type": scope_type,
        "method": method,
        "path": path,
        "headers": raw_headers,
        "scheme": scheme,
        "query_string": b"",
    }
    if client is not None:
        scope["client"] = client
    return scope


def _collect_send():
    """Return ``(messages, send)`` where ``send`` is an async callable that
    appends each ASGI message to the ``messages`` list."""
    messages = []

    async def send(message):
        messages.append(message)

    return messages, send


async def _receive():
    """Minimal ASGI receive: a single empty-body HTTP request event."""
    return {"type": "http.request", "body": b"", "more_body": False}


def _run(coro):
    """Run an awaitable to completion on an event loop.

    Uses ``asyncio.get_event_loop().run_until_complete`` per the test design; on
    Python 3.12 ``get_event_loop`` warns when no loop is current, so we create
    and install one in that case (and silence the transitional DeprecationWarning).
    """
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro)


def _status_of(messages):
    """Return the HTTP status code from the first ``http.response.start`` message,
    or ``None`` if the middleware never started a response itself."""
    for msg in messages:
        if msg.get("type") == "http.response.start":
            return msg.get("status")
    return None


def _headers_of(messages):
    """Return response headers (as a list of (bytes, bytes)) from the
    ``http.response.start`` message, or ``[]`` if none."""
    for msg in messages:
        if msg.get("type") == "http.response.start":
            return list(msg.get("headers", []))
    return []


class _RecordingApp:
    """A downstream ASGI app that records whether it was called and sends 200 OK."""

    def __init__(self):
        self.called = False
        self.last_scope = None

    async def __call__(self, scope, receive, send):
        self.called = True
        self.last_scope = scope
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})


# ── _parse_bearer_token ───────────────────────────────────────────────────────

class TestParseBearerToken(unittest.TestCase):
    def test_well_formed_token(self):
        from transport.auth import _parse_bearer_token
        self.assertEqual(_parse_bearer_token("Bearer abc123"), "abc123")

    def test_case_insensitive_scheme(self):
        from transport.auth import _parse_bearer_token
        self.assertEqual(_parse_bearer_token("BEARER mytoken"), "mytoken")

    def test_missing_scheme_returns_none(self):
        from transport.auth import _parse_bearer_token
        self.assertIsNone(_parse_bearer_token("abc123xyz"))

    def test_wrong_scheme_returns_none(self):
        from transport.auth import _parse_bearer_token
        self.assertIsNone(_parse_bearer_token("Basic abc123"))

    def test_token_with_embedded_space_returns_none(self):
        from transport.auth import _parse_bearer_token
        self.assertIsNone(_parse_bearer_token("Bearer a b"))

    def test_empty_string_returns_none(self):
        from transport.auth import _parse_bearer_token
        self.assertIsNone(_parse_bearer_token(""))

    def test_too_short_returns_none(self):
        from transport.auth import _parse_bearer_token
        # Fewer than 8 characters is rejected before scheme parsing.
        self.assertIsNone(_parse_bearer_token("Bear x"))


# ── _parse_rate_limit_var ─────────────────────────────────────────────────────

class TestParseRateLimitVar(unittest.TestCase):
    _VAR = "GA_RATE_LIMIT_TEST_VAR"

    def test_valid_env_var_parsed(self):
        from transport.auth import _parse_rate_limit_var
        with unittest.mock.patch.dict(os.environ, {self._VAR: "10:60"}, clear=True):
            self.assertEqual(_parse_rate_limit_var(self._VAR, 5, 30), (10, 60))

    def test_env_var_absent_returns_defaults(self):
        from transport.auth import _parse_rate_limit_var
        with unittest.mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(_parse_rate_limit_var(self._VAR, 7, 45), (7, 45))

    def test_non_integer_returns_defaults_and_warns(self):
        from transport.auth import _parse_rate_limit_var
        with unittest.mock.patch.dict(os.environ, {self._VAR: "notanumber:60"}, clear=True):
            with self.assertLogs("transport.server", level="WARNING") as cm:
                result = _parse_rate_limit_var(self._VAR, 5, 30)
        self.assertEqual(result, (5, 30))
        self.assertTrue(any("WARNING" in line for line in cm.output))

    def test_zero_count_returns_defaults_and_warns(self):
        from transport.auth import _parse_rate_limit_var
        with unittest.mock.patch.dict(os.environ, {self._VAR: "0:60"}, clear=True):
            with self.assertLogs("transport.server", level="WARNING") as cm:
                result = _parse_rate_limit_var(self._VAR, 5, 30)
        self.assertEqual(result, (5, 30))
        self.assertTrue(cm.output)

    def test_negative_window_returns_defaults_and_warns(self):
        from transport.auth import _parse_rate_limit_var
        with unittest.mock.patch.dict(os.environ, {self._VAR: "10:-1"}, clear=True):
            with self.assertLogs("transport.server", level="WARNING") as cm:
                result = _parse_rate_limit_var(self._VAR, 5, 30)
        self.assertEqual(result, (5, 30))
        self.assertTrue(cm.output)


# ── _build_rate_limiters ──────────────────────────────────────────────────────

class TestBuildRateLimiters(unittest.TestCase):
    def test_master_switch_false_returns_none(self):
        from transport.auth import _build_rate_limiters
        with unittest.mock.patch.dict(os.environ, {"GA_RATE_LIMIT_ENABLED": "false"}, clear=True):
            self.assertIsNone(_build_rate_limiters())

    def test_master_switch_true_returns_populated_dict(self):
        from transport.auth import _build_rate_limiters
        with unittest.mock.patch.dict(os.environ, {"GA_RATE_LIMIT_ENABLED": "true"}, clear=True):
            limiters = _build_rate_limiters()
        self.assertIsNotNone(limiters)
        for key in ("login_post", "login_get", "files", "crew_api", "mcp", "dashboard_auth"):
            self.assertIn(key, limiters)

    def test_dashboard_volume_bucket_remains_600_requests_per_60_seconds(self):
        from transport.auth import _build_rate_limiters
        with unittest.mock.patch.dict(os.environ, {"GA_RATE_LIMIT_ENABLED": "true"}, clear=True):
            limiter = _build_rate_limiters()["dashboard_auth"]
        self.assertEqual(limiter.max_requests, 600)
        self.assertEqual(limiter.window_secs, 60)


# ── _request_source / _verified_client_source (TRN-389) ───────────────────────

def _networks(*cidrs):
    import ipaddress
    return [ipaddress.ip_network(cidr) for cidr in cidrs]


class _FakeScopeRequest:
    """Minimal stand-in for a Starlette Request: exposes .scope only."""

    def __init__(self, scope):
        self.scope = scope


class TestRequestSource(unittest.TestCase):
    def test_xff_first_hop_from_trusted_peer(self):
        from transport.auth import _request_source
        scope = _make_scope(
            "GET", "/", headers={"x-forwarded-for": "1.2.3.4, 5.6.7.8"},
            client=("10.0.0.2", 1),
        )
        self.assertEqual(_request_source(scope, _networks("10.0.0.0/8")), "1.2.3.4")

    def test_xff_from_untrusted_peer_is_ignored(self):
        from transport.auth import _request_source
        scope = _make_scope(
            "GET", "/", headers={"x-forwarded-for": "1.2.3.4"},
            client=("203.0.113.9", 1),
        )
        self.assertEqual(
            _request_source(scope, _networks("10.0.0.0/8")), "203.0.113.9"
        )

    def test_malformed_xff_from_trusted_peer_falls_back_to_peer(self):
        from transport.auth import _request_source
        scope = _make_scope(
            "GET", "/", headers={"x-forwarded-for": "not-an-ip"},
            client=("10.0.0.2", 1),
        )
        self.assertEqual(
            _request_source(scope, _networks("10.0.0.0/8")), "10.0.0.2"
        )

    def test_duplicate_xff_from_trusted_peer_falls_back_to_peer(self):
        from transport.auth import _request_source
        scope = _make_scope("GET", "/", client=("10.0.0.2", 1))
        scope["headers"] = [
            (b"x-forwarded-for", b"1.2.3.4"),
            (b"x-forwarded-for", b"5.6.7.8"),
        ]
        self.assertEqual(
            _request_source(scope, _networks("10.0.0.0/8")), "10.0.0.2"
        )

    def test_no_networks_configured_ignores_xff(self):
        from transport.auth import _request_source
        scope = _make_scope(
            "GET", "/", headers={"x-forwarded-for": "1.2.3.4"},
            client=("10.0.0.2", 1),
        )
        self.assertEqual(_request_source(scope), "10.0.0.2")

    def test_direct_ipv4_peer(self):
        from transport.auth import _request_source
        scope = _make_scope("GET", "/", client=("198.51.100.4", 1234))
        self.assertEqual(_request_source(scope), "198.51.100.4")

    def test_direct_ipv6_peer(self):
        from transport.auth import _request_source
        scope = _make_scope("GET", "/", client=("2001:db8::1", 1234))
        self.assertEqual(_request_source(scope), "2001:db8::1")

    def test_portal_identity_requires_validated_secret(self):
        from transport.auth import _request_source
        headers = {"x-ghostship-client-ip": "198.51.100.23"}
        unvalidated = _make_scope("GET", "/", headers=headers, client=("10.0.0.2", 1))
        self.assertEqual(_request_source(unvalidated), "10.0.0.2")
        validated = _make_scope("GET", "/", headers=headers, client=("10.0.0.2", 1))
        validated["_ga_transport_secret_validated"] = True
        # Empty trusted CIDRs — Portal separation must not need any config.
        self.assertEqual(_request_source(validated), "198.51.100.23")

    def test_portal_malformed_identity_falls_back_to_peer(self):
        from transport.auth import _request_source
        scope = _make_scope(
            "GET", "/", headers={"x-ghostship-client-ip": "not-an-ip"},
            client=("10.0.0.2", 1),
        )
        scope["_ga_transport_secret_validated"] = True
        self.assertEqual(_request_source(scope), "10.0.0.2")

    def test_asgi_client_ip_when_no_xff(self):
        from transport.auth import _request_source
        scope = _make_scope("GET", "/", client=("10.0.0.1", 1234))
        self.assertEqual(_request_source(scope), "10.0.0.1")

    def test_none_when_source_unavailable(self):
        from transport.auth import _request_source
        scope = {"type": "http", "headers": []}  # no headers, no client
        self.assertIsNone(_request_source(scope))

    def test_request_caller_uses_same_resolution_as_scope(self):
        from transport.auth import _request_source
        scope = _make_scope(
            "GET", "/", headers={"x-forwarded-for": "1.2.3.4"},
            client=("10.0.0.2", 1),
        )
        networks = _networks("10.0.0.0/8")
        self.assertEqual(
            _request_source(_FakeScopeRequest(scope), networks),
            _request_source(scope, networks),
        )
        # Malformed metadata: Request and scope callers share the peer fallback.
        bad = _make_scope(
            "GET", "/", headers={"x-forwarded-for": "nope"},
            client=("10.0.0.2", 1),
        )
        self.assertEqual(
            _request_source(_FakeScopeRequest(bad), networks),
            _request_source(bad, networks),
        )
        self.assertEqual(_request_source(_FakeScopeRequest(bad), networks), "10.0.0.2")


# ── _verified_request_scheme (TRN-389) ────────────────────────────────────────

class TestVerifiedRequestScheme(unittest.TestCase):
    def test_direct_https_is_authoritative(self):
        from transport.auth import _verified_request_scheme
        scope = _make_scope("GET", "/", scheme="https")
        self.assertEqual(_verified_request_scheme(scope), "https")

    def test_portal_scheme_requires_validated_secret(self):
        from transport.auth import _verified_request_scheme
        headers = {"x-ghostship-scheme": "https"}
        unvalidated = _make_scope("GET", "/", headers=headers)
        self.assertEqual(_verified_request_scheme(unvalidated), "http")
        validated = _make_scope("GET", "/", headers=headers)
        validated["_ga_transport_secret_validated"] = True
        self.assertEqual(_verified_request_scheme(validated), "https")

    def test_trusted_proxy_xfp_https(self):
        from transport.auth import _verified_request_scheme
        scope = _make_scope(
            "GET", "/", headers={"x-forwarded-proto": "https"},
            client=("10.0.0.2", 1),
        )
        self.assertEqual(
            _verified_request_scheme(scope, _networks("10.0.0.0/8")), "https"
        )

    def test_untrusted_peer_xfp_is_ignored(self):
        from transport.auth import _verified_request_scheme
        scope = _make_scope(
            "GET", "/", headers={"x-forwarded-proto": "https"},
            client=("203.0.113.9", 1),
        )
        self.assertEqual(
            _verified_request_scheme(scope, _networks("10.0.0.0/8")), "http"
        )

    def test_plaintext_without_metadata_stays_http(self):
        from transport.auth import _verified_request_scheme
        scope = _make_scope("GET", "/", client=("10.0.0.2", 1))
        self.assertEqual(
            _verified_request_scheme(scope, _networks("10.0.0.0/8")), "http"
        )


# ── TransportSecretMiddleware ─────────────────────────────────────────────────

class TestTransportSecretMiddleware(unittest.TestCase):
    def _make(self, secret):
        from transport.auth import TransportSecretMiddleware
        app = _RecordingApp()
        return TransportSecretMiddleware(app, transport_secret=secret), app

    def test_correct_token_passes_through(self):
        mw, app = self._make("s3cr3t")
        scope = _make_scope("GET", "/mcp", headers={"x-transport-token": "s3cr3t"})
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(app.called)
        self.assertNotEqual(_status_of(messages), 401)
        self.assertTrue(scope.get("_ga_transport_secret_validated"))

    def test_wrong_token_returns_401(self):
        mw, app = self._make("s3cr3t")
        scope = _make_scope("GET", "/mcp", headers={"x-transport-token": "wrong"})
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertFalse(app.called)
        self.assertEqual(_status_of(messages), 401)
        self.assertNotIn("_ga_transport_secret_validated", scope)

    def test_missing_token_returns_401(self):
        mw, app = self._make("s3cr3t")
        scope = _make_scope("GET", "/mcp")
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertFalse(app.called)
        self.assertEqual(_status_of(messages), 401)

    def test_empty_secret_passthrough(self):
        mw, app = self._make("")
        scope = _make_scope("GET", "/mcp", headers={"x-transport-token": "anything"})
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(app.called)
        self.assertNotIn("_ga_transport_secret_validated", scope)

    def test_websocket_wrong_token_is_denied_before_downstream(self):
        mw, app = self._make("s3cr3t")
        scope = _make_scope("GET", "/ws", headers={"x-transport-token": "wrong"}, scope_type="websocket")
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertFalse(app.called)
        self.assertEqual(messages, [{"type": "websocket.close", "code": 1008}])

    def test_websocket_valid_token_passes(self):
        mw, app = self._make("s3cr3t")
        scope = _make_scope("GET", "/ws", headers={"x-transport-token": "s3cr3t"}, scope_type="websocket")
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(app.called)
        self.assertEqual(messages[0]["type"], "http.response.start")

    def test_websocket_missing_token_is_denied_with_http_response_extension(self):
        mw, app = self._make("s3cr3t")
        scope = _make_scope("GET", "/ws", scope_type="websocket")
        scope["extensions"] = {"websocket.http.response": {}}
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertFalse(app.called)
        self.assertEqual(messages[0]["type"], "websocket.http.response.start")
        self.assertEqual(messages[0]["status"], 401)

    def test_websocket_duplicate_tokens_are_denied(self):
        mw, app = self._make("s3cr3t")
        scope = _make_scope("GET", "/ws", scope_type="websocket")
        scope["headers"] = [
            (b"x-transport-token", b"s3cr3t"),
            (b"x-transport-token", b"s3cr3t"),
        ]
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertFalse(app.called)
        self.assertEqual(messages[0]["type"], "websocket.close")

    def test_other_non_http_scope_still_passes_through(self):
        mw, app = self._make("s3cr3t")
        scope = _make_scope("", "/", scope_type="lifespan")
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(app.called)

    def test_constant_time_compare_used(self):
        mw, app = self._make("s3cr3t")
        scope = _make_scope("GET", "/mcp", headers={"x-transport-token": "s3cr3t"})
        messages, send = _collect_send()
        with unittest.mock.patch("transport.auth.hmac.compare_digest", wraps=hmac.compare_digest) as spy:
            _run(mw(scope, _receive, send))
        self.assertTrue(spy.called)


# ── RateLimitMiddleware ───────────────────────────────────────────────────────

class TestRateLimitMiddleware(unittest.TestCase):
    def _limiter(self, max_requests=5, window_secs=60):
        from transport import security as _security
        return _security.RateLimiter(max_requests=max_requests, window_secs=float(window_secs))

    def _make_middleware(self, limiters, api_key="", trusted_proxy_networks=None):
        from transport.auth import RateLimitMiddleware
        app = _RecordingApp()
        return RateLimitMiddleware(
            app,
            limiters,
            api_key=api_key,
            trusted_proxy_networks=trusted_proxy_networks,
        ), app

    def _caller_key(self, peer_ip, forwarded_for=None, trusted_cidrs=None):
        import ipaddress

        networks = [ipaddress.ip_network(cidr) for cidr in (trusted_cidrs or [])]
        headers = {}
        if forwarded_for is not None:
            headers["x-forwarded-for"] = forwarded_for
        mw, _ = self._make_middleware({}, trusted_proxy_networks=networks)
        scope = _make_scope("POST", "/login", client=(peer_ip, 1), headers=headers)
        return mw._caller_key(scope, None)

    def test_health_exempt(self):
        limiter = self._limiter(max_requests=1)
        mw, app = self._make_middleware({"login_get": limiter})
        scope = _make_scope("GET", "/health")
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(app.called)
        self.assertFalse(limiter._hits)  # no limiter state recorded

    def test_version_exempt(self):
        limiter = self._limiter(max_requests=1)
        mw, app = self._make_middleware({"login_get": limiter})
        scope = _make_scope("GET", "/version")
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(app.called)
        self.assertFalse(limiter._hits)

    def test_first_request_within_limit_passes(self):
        limiter = self._limiter(max_requests=5, window_secs=60)
        mw, app = self._make_middleware({"login_post": limiter})
        scope = _make_scope("POST", "/login", client=("9.9.9.9", 1))
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(app.called)
        self.assertNotEqual(_status_of(messages), 429)

    def test_unclassified_without_bearer_uses_mcp_limiter(self):
        limiter = self._limiter(max_requests=1, window_secs=60)
        mw, app = self._make_middleware({"mcp": limiter}, api_key="secret-key")
        for expect_limited in (False, True):
            app.called = False
            messages, send = _collect_send()
            _run(mw(_make_scope("POST", "/logout", client=("9.9.9.9", 1)), _receive, send))
            self.assertEqual(app.called, not expect_limited)
            self.assertEqual(_status_of(messages) == 429, expect_limited)

    def test_unclassified_with_valid_bearer_is_not_rate_limited(self):
        limiter = self._limiter(max_requests=1, window_secs=60)
        mw, app = self._make_middleware({"mcp": limiter}, api_key="secret-key")
        for _ in range(3):
            app.called = False
            messages, send = _collect_send()
            scope = _make_scope(
                "POST",
                "/logout",
                headers={"authorization": "Bearer secret-key"},
                client=("9.9.9.9", 1),
            )
            _run(mw(scope, _receive, send))
            self.assertTrue(app.called)

    def test_over_limit_returns_429(self):
        limiter = self._limiter(max_requests=2, window_secs=60)
        mw, app = self._make_middleware({"login_post": limiter})
        # Exhaust the limit from one IP.
        for _ in range(2):
            app.called = False
            messages, send = _collect_send()
            _run(mw(_make_scope("POST", "/login", client=("9.9.9.9", 1)), _receive, send))
            self.assertTrue(app.called)
        # Third request over the limit → 429, downstream NOT called.
        app.called = False
        messages, send = _collect_send()
        _run(mw(_make_scope("POST", "/login", client=("9.9.9.9", 1)), _receive, send))
        self.assertFalse(app.called)
        self.assertEqual(_status_of(messages), 429)
        header_names = {k for k, _ in _headers_of(messages)}
        self.assertIn(b"retry-after", header_names)

    def test_caller_key_ip_only_when_no_bearer(self):
        # Two different IPs are tracked separately: exhaust IP A, then IP B still passes.
        limiter = self._limiter(max_requests=1, window_secs=60)
        mw, app = self._make_middleware({"login_post": limiter})
        # IP A: first passes, second is at limit (429).
        _run(mw(_make_scope("POST", "/login", client=("1.1.1.1", 1)), _receive, _collect_send()[1]))
        messages_a, send_a = _collect_send()
        app.called = False
        _run(mw(_make_scope("POST", "/login", client=("1.1.1.1", 1)), _receive, send_a))
        self.assertEqual(_status_of(messages_a), 429)
        # IP B: fresh key, passes.
        messages_b, send_b = _collect_send()
        app.called = False
        _run(mw(_make_scope("POST", "/login", client=("2.2.2.2", 1)), _receive, send_b))
        self.assertTrue(app.called)
        self.assertNotEqual(_status_of(messages_b), 429)

    def test_invalid_bearers_share_source_bucket(self):
        # Invalid credentials do not create token-specific buckets.
        limiter = self._limiter(max_requests=1, window_secs=60)
        mw, app = self._make_middleware(
            {"login_post": limiter}, api_key="configured-key"
        )
        scope1 = _make_scope("POST", "/login", client=("3.3.3.3", 1),
                             headers={"authorization": "Bearer tokenAAAA"})
        scope2 = _make_scope("POST", "/login", client=("3.3.3.3", 1),
                             headers={"authorization": "Bearer tokenBBBB"})
        messages1, send1 = _collect_send()
        app.called = False
        _run(mw(scope1, _receive, send1))
        self.assertTrue(app.called)
        self.assertNotEqual(_status_of(messages1), 429)
        messages2, send2 = _collect_send()
        app.called = False
        _run(mw(scope2, _receive, send2))
        self.assertFalse(app.called)
        self.assertEqual(_status_of(messages2), 429)
        self.assertEqual(set(limiter._hits), {"3.3.3.3"})

    def test_caller_key_uses_sha256_prefix_and_source_ip(self):
        import hashlib

        token = "tokenAAAA"
        mw, _ = self._make_middleware({})
        scope = _make_scope("POST", "/login", client=("3.3.3.3", 1))

        key = mw._caller_key(scope, token)

        self.assertEqual(key, f"{hashlib.sha256(token.encode()).hexdigest()[:8]}:3.3.3.3")
        self.assertNotIn(token, key)

    def test_same_bearer_and_ip_share_rate_limit_bucket(self):
        limiter = self._limiter(max_requests=1, window_secs=60)
        mw, app = self._make_middleware(
            {"login_post": limiter}, api_key="tokenAAAA"
        )
        scope = _make_scope(
            "POST",
            "/login",
            client=("3.3.3.3", 1),
            headers={"authorization": "Bearer tokenAAAA"},
        )

        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(app.called)
        self.assertNotEqual(_status_of(messages), 429)

        app.called = False
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertFalse(app.called)
        self.assertEqual(_status_of(messages), 429)

    def test_credential_rotation_uses_only_the_current_key_identity(self):
        limiter = self._limiter(max_requests=1, window_secs=60)
        mw, app = self._make_middleware(
            {"login_post": limiter}, api_key="current-key"
        )

        # A previous credential is no longer authenticated, so it shares IP state.
        old_scope = _make_scope(
            "POST", "/login", client=("3.3.3.3", 1),
            headers={"authorization": "Bearer previous-key"},
        )
        messages, send = _collect_send()
        _run(mw(old_scope, _receive, send))
        self.assertTrue(app.called)

        # An unauthenticated request from that IP shares the same quota.
        app.called = False
        messages, send = _collect_send()
        _run(mw(_make_scope("POST", "/login", client=("3.3.3.3", 1)), _receive, send))
        self.assertFalse(app.called)
        self.assertEqual(_status_of(messages), 429)

        # The current key gets its own hashed identity without storing the key.
        app.called = False
        messages, send = _collect_send()
        current_scope = _make_scope(
            "POST", "/login", client=("3.3.3.3", 1),
            headers={"authorization": "Bearer current-key"},
        )
        _run(mw(current_scope, _receive, send))
        self.assertTrue(app.called)
        import hashlib
        current_hash = hashlib.sha256(b"current-key").hexdigest()[:8]
        self.assertIn(f"{current_hash}:3.3.3.3", limiter._hits)
        self.assertNotIn("current-key", " ".join(limiter._hits))

    def test_capacity_returns_429_without_evicting_active_bucket(self):
        from transport.security import RateLimiter

        limiter = RateLimiter(max_requests=2, window_secs=60.0, max_keys=1)
        mw, app = self._make_middleware({"login_post": limiter})
        messages, send = _collect_send()
        _run(mw(_make_scope("POST", "/login", client=("1.1.1.1", 1)), _receive, send))
        self.assertTrue(app.called)

        app.called = False
        messages, send = _collect_send()
        _run(mw(_make_scope("POST", "/login", client=("2.2.2.2", 1)), _receive, send))
        self.assertFalse(app.called)
        self.assertEqual(_status_of(messages), 429)
        self.assertEqual(set(limiter._hits), {"1.1.1.1"})

        # Existing active callers keep their bucket and quota at capacity.
        app.called = False
        messages, send = _collect_send()
        _run(mw(_make_scope("POST", "/login", client=("1.1.1.1", 1)), _receive, send))
        self.assertTrue(app.called)

    def test_trusted_peer_uses_forwarded_address(self):
        self.assertEqual(
            self._caller_key("10.4.0.8", "198.51.100.23", ["10.4.0.0/16"]),
            "198.51.100.23",
        )

    def test_untrusted_peer_ignores_forwarded_address(self):
        self.assertEqual(
            self._caller_key("192.0.2.25", "198.51.100.23", ["10.4.0.0/16"]),
            "192.0.2.25",
        )

    def test_trusted_peer_without_forwarded_header_falls_back_to_peer(self):
        self.assertEqual(
            self._caller_key("10.4.0.8", trusted_cidrs=["10.4.0.0/16"]),
            "10.4.0.8",
        )

    def test_trusted_peer_uses_first_of_multiple_forwarded_hops(self):
        self.assertEqual(
            self._caller_key(
                "10.4.0.8",
                "198.51.100.23, 192.0.2.10",
                ["10.4.0.0/16"],
            ),
            "198.51.100.23",
        )

    def test_empty_trusted_proxy_list_ignores_forwarded_address(self):
        self.assertEqual(
            self._caller_key("10.4.0.8", "198.51.100.23"),
            "10.4.0.8",
        )

    def test_unmatched_path_passthrough(self):
        limiter = self._limiter(max_requests=1)
        mw, app = self._make_middleware({"login_post": limiter})
        scope = _make_scope("GET", "/some/other/path")
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(app.called)
        self.assertFalse(limiter._hits)  # no record on unmatched path

    def test_login_post_matched(self):
        limiter = self._limiter(max_requests=5)
        mw, app = self._make_middleware({"login_post": limiter})
        _run(mw(_make_scope("POST", "/login", client=("5.5.5.5", 1)), _receive, _collect_send()[1]))
        self.assertTrue(limiter._hits)  # login_post limiter consumed

    def test_login_get_matched(self):
        limiter = self._limiter(max_requests=5)
        mw, app = self._make_middleware({"login_get": limiter})
        _run(mw(_make_scope("GET", "/login", client=("5.5.5.6", 1)), _receive, _collect_send()[1]))
        self.assertTrue(limiter._hits)

    def test_files_path_matched(self):
        limiter = self._limiter(max_requests=5)
        mw, app = self._make_middleware({"files": limiter})
        _run(mw(_make_scope("GET", "/files/abc", client=("5.5.5.7", 1)), _receive, _collect_send()[1]))
        self.assertTrue(limiter._hits)

    def test_crew_api_path_matched(self):
        limiter = self._limiter(max_requests=5)
        mw, app = self._make_middleware({"crew_api": limiter})
        _run(mw(_make_scope("GET", "/crews/xyz/api/foo", client=("5.5.5.8", 1)), _receive, _collect_send()[1]))
        self.assertTrue(limiter._hits)

    def test_mcp_path_matched(self):
        limiter = self._limiter(max_requests=5)
        mw, app = self._make_middleware({"mcp": limiter})
        _run(mw(_make_scope("GET", "/mcp/list", client=("5.5.5.9", 1)), _receive, _collect_send()[1]))
        self.assertTrue(limiter._hits)

    def test_dashboard_auth_get_matched(self):
        """GET /dashboard/auth is matched to the dashboard_auth limiter."""
        limiter = self._limiter(max_requests=5)
        mw, app = self._make_middleware({"dashboard_auth": limiter})
        _run(mw(_make_scope("GET", "/dashboard/auth", client=("5.5.5.10", 1)), _receive, _collect_send()[1]))
        self.assertTrue(limiter._hits)  # dashboard_auth limiter consumed

    def test_dashboard_login_post_matched(self):
        """POST /dashboard/login is matched to the dashboard_auth limiter."""
        limiter = self._limiter(max_requests=5)
        mw, app = self._make_middleware({"dashboard_auth": limiter})
        _run(mw(_make_scope("POST", "/dashboard/login", client=("5.5.5.11", 1)), _receive, _collect_send()[1]))
        self.assertTrue(limiter._hits)  # dashboard_auth limiter consumed

    def test_trusted_cidr_source_applies_to_every_rate_limited_endpoint(self):
        import ipaddress

        keys = ("login_get", "login_post", "files", "crew_api", "mcp", "dashboard_auth")
        limiter = self._limiter(max_requests=600, window_secs=60)
        mw, _app = self._make_middleware(
            {key: limiter for key in keys},
            trusted_proxy_networks=[ipaddress.ip_network("10.0.0.0/8")],
        )
        endpoints = (
            ("GET", "/login"), ("POST", "/login"), ("GET", "/files/a"),
            ("GET", "/crews/a/api/status"), ("GET", "/mcp"),
            ("POST", "/dashboard/login"), ("GET", "/dashboard/auth"),
        )
        for method, path in endpoints:
            scope = _make_scope(
                method, path, headers={"x-forwarded-for": "198.51.100.23, 10.0.0.1"},
                client=("10.0.0.2", 5555),
            )
            self.assertIsNotNone(mw._match_endpoint(method, path))
            _run(mw(scope, _receive, _collect_send()[1]))
        self.assertEqual(len(limiter._hits["198.51.100.23"]), len(endpoints))


# ── BearerAuthMiddleware — pass-through and rejection paths ───────────────────

class TestBearerAuthMiddleware(unittest.TestCase):
    def _make_mw(self, api_key, routes=None, public_routes=None, file_app=None):
        from transport.auth import BearerAuthMiddleware
        app = _RecordingApp()
        mw = BearerAuthMiddleware(
            app, api_key=api_key, file_app=file_app,
            routes=routes, public_routes=public_routes,
        )
        return mw, app

    def test_correct_bearer_passes(self):
        mw, app = self._make_mw("thekey123")
        scope = _make_scope("GET", "/mcp", headers={"authorization": "Bearer thekey123"})
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(app.called)
        self.assertNotEqual(_status_of(messages), 401)

    def test_wrong_bearer_returns_401(self):
        mw, app = self._make_mw("thekey123")
        scope = _make_scope("GET", "/mcp", headers={"authorization": "Bearer wrongkey9"})
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertFalse(app.called)
        self.assertEqual(_status_of(messages), 401)
        header_names = {k.lower() for k, _ in _headers_of(messages)}
        self.assertIn(b"www-authenticate", header_names)

    def test_missing_auth_header_returns_401(self):
        mw, app = self._make_mw("thekey123")
        scope = _make_scope("GET", "/mcp")
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertFalse(app.called)
        self.assertEqual(_status_of(messages), 401)

    def test_duplicate_auth_headers_returns_401(self):
        mw, app = self._make_mw("thekey123")
        scope = _make_scope("GET", "/mcp")
        # Two authorization headers — construct the raw list directly.
        scope["headers"] = [
            (b"authorization", b"Bearer thekey123"),
            (b"authorization", b"Bearer thekey123"),
        ]
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertFalse(app.called)
        self.assertEqual(_status_of(messages), 401)

    def test_malformed_auth_header_returns_401(self):
        mw, app = self._make_mw("thekey123")
        scope = _make_scope("GET", "/mcp", headers={"authorization": "Token abc"})
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertFalse(app.called)
        self.assertEqual(_status_of(messages), 401)

    def test_health_bypasses_bearer(self):
        from starlette.responses import PlainTextResponse
        served = {"flag": False}

        async def health(request):
            served["flag"] = True
            return PlainTextResponse("ok")

        # /health is bearer-exempt: it is served by its registered route handler
        # without any Authorization header, even when api_key is set.
        mw, app = self._make_mw("thekey123", routes={("GET", "/health"): health})
        scope = _make_scope("GET", "/health")  # no auth header
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(served["flag"])
        self.assertNotEqual(_status_of(messages), 401)

    def test_empty_api_key_passthrough(self):
        mw, app = self._make_mw("")
        scope = _make_scope("GET", "/mcp")  # no auth header
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(app.called)

    def test_constant_time_compare_used(self):
        mw, app = self._make_mw("thekey123")
        scope = _make_scope("GET", "/mcp", headers={"authorization": "Bearer thekey123"})
        messages, send = _collect_send()
        with unittest.mock.patch("transport.auth.hmac.compare_digest", wraps=hmac.compare_digest) as spy:
            _run(mw(scope, _receive, send))
        self.assertTrue(spy.called)

    def test_audit_event_emitted_on_rejection(self):
        mw, app = self._make_mw("thekey123")
        scope = _make_scope("GET", "/mcp", headers={"authorization": "Bearer wrongkey9"})
        messages, send = _collect_send()
        with unittest.mock.patch("transport.auth._security.audit_auth_event") as audit:
            _run(mw(scope, _receive, send))
        self.assertTrue(audit.called)
        _, kwargs = audit.call_args
        self.assertEqual(kwargs.get("outcome"), "denied")


# ── BearerAuthMiddleware — verified attribution (TRN-389) ─────────────────────

class TestBearerVerifiedAttribution(unittest.TestCase):
    """Bearer lockout and denial audits attribute the verified client source."""

    def _make_mw(self, api_key="thekey123", trusted_proxy_networks=None):
        from transport.auth import BearerAuthMiddleware
        app = _RecordingApp()
        mw = BearerAuthMiddleware(
            app, api_key=api_key, trusted_proxy_networks=trusted_proxy_networks,
        )
        return mw, app

    def _portal_scope(self, client_ip, peer="10.0.0.2", headers=None):
        """A request that passed the transport-secret gate with Portal metadata."""
        raw = [(b"x-ghostship-client-ip", client_ip.encode())]
        for name, value in (headers or {}).items():
            raw.append((name.lower().encode(), value.encode()))
        scope = _make_scope("GET", "/mcp", client=(peer, 5555))
        scope["headers"] = raw
        scope["_ga_transport_secret_validated"] = True
        return scope

    def _failed_request(self, mw, scope):
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        return _status_of(messages)

    def test_separate_portal_clients_have_independent_lockouts(self):
        # Standard Portal, empty custom CIDRs: the shared socket peer must not
        # pool clients — each Portal-owned IP gets its own throttle bucket.
        mw, app = self._make_mw()
        for _ in range(10):  # default: 10 failures / 300 s
            self.assertEqual(
                self._failed_request(mw, self._portal_scope("198.51.100.23")), 401
            )
        # Client A is locked out …
        self.assertEqual(
            self._failed_request(mw, self._portal_scope("198.51.100.23")), 429
        )
        # … while client B through the same Portal peer is unaffected.
        self.assertEqual(
            self._failed_request(mw, self._portal_scope("198.51.100.24")), 401
        )
        self.assertFalse(app.called)

    def test_untrusted_forwarded_header_cannot_split_lockout_bucket(self):
        # A direct peer forging X-Forwarded-For cannot escape its own bucket.
        mw, app = self._make_mw(trusted_proxy_networks=_networks("10.0.0.0/8"))
        for i in range(10):
            scope = _make_scope(
                "GET", "/mcp", client=("203.0.113.9", 1),
                headers={"x-forwarded-for": f"198.51.100.{i}"},
            )
            self.assertEqual(self._failed_request(mw, scope), 401)
        # The forged-header victim bucket is untouched; the real peer is locked.
        scope = _make_scope("GET", "/mcp", client=("203.0.113.9", 1))
        self.assertEqual(self._failed_request(mw, scope), 429)
        self.assertFalse(app.called)

    def test_trusted_proxy_attribution_for_lockout(self):
        # A configured custom proxy: failures attribute to the valid XFF first hop.
        mw, app = self._make_mw(trusted_proxy_networks=_networks("10.0.0.0/8"))
        for _ in range(10):
            scope = _make_scope(
                "GET", "/mcp", client=("10.0.0.2", 1),
                headers={"x-forwarded-for": "198.51.100.23, 10.0.0.3"},
            )
            self.assertEqual(self._failed_request(mw, scope), 401)
        self.assertEqual(
            self._failed_request(
                mw,
                _make_scope(
                    "GET", "/mcp", client=("10.0.0.2", 1),
                    headers={"x-forwarded-for": "198.51.100.23"},
                ),
            ),
            429,
        )
        self.assertFalse(app.called)

    def test_denial_audit_uses_verified_source(self):
        # Denial audits carry the verified source, never a forged header.
        mw, app = self._make_mw(trusted_proxy_networks=_networks("10.0.0.0/8"))
        forged = _make_scope(
            "GET", "/mcp", client=("203.0.113.9", 1),
            headers={"x-forwarded-for": "1.2.3.4"},
        )
        with unittest.mock.patch("transport.auth._security.audit_auth_event") as audit:
            self._failed_request(mw, forged)
        self.assertEqual(audit.call_args.kwargs.get("source"), "203.0.113.9")

        portal = self._portal_scope("198.51.100.23")
        with unittest.mock.patch("transport.auth._security.audit_auth_event") as audit:
            self._failed_request(mw, portal)
        self.assertEqual(audit.call_args.kwargs.get("source"), "198.51.100.23")

    def test_dashboard_login_and_volume_limits_unchanged(self):
        # TRN-389 leaves the dashboard login limiter and the request-volume
        # bucket policy in their own scopes: DashboardGate keeps its own
        # resolution and RateLimitMiddleware keeps the TRN-339 key construction.
        from transport.auth import RateLimitMiddleware
        mw, _app = self._make_mw()
        self.assertEqual(mw._trusted_proxy_networks, [])
        volume = RateLimitMiddleware(_RecordingApp(), limiters={}, api_key="k")
        scope = _make_scope(
            "GET", "/mcp", client=("10.0.0.2", 1),
            headers={"x-forwarded-for": "198.51.100.23"},
        )
        # Empty CIDRs — volume keys ignore XFF even though portal metadata is
        # absent; the peer is the bucket key (TRN-339 contract preserved).
        self.assertEqual(volume._caller_key(scope, None), "10.0.0.2")


# ── BearerAuthMiddleware — route dispatch ─────────────────────────────────────

class TestBearerAuthRouteDispatch(unittest.TestCase):
    def _make_mw(self, api_key, routes=None, public_routes=None, file_app=None):
        from transport.auth import BearerAuthMiddleware
        app = _RecordingApp()
        mw = BearerAuthMiddleware(
            app, api_key=api_key, file_app=file_app,
            routes=routes, public_routes=public_routes,
        )
        return mw, app

    def test_public_route_dispatched_without_auth(self):
        from starlette.responses import PlainTextResponse
        called = {"flag": False}

        async def handler(request):
            called["flag"] = True
            return PlainTextResponse("pub")

        mw, app = self._make_mw("thekey123", public_routes={("GET", "/pub"): handler})
        scope = _make_scope("GET", "/pub")  # no Authorization header
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(called["flag"])
        self.assertFalse(app.called)

    def test_files_forwarded_to_file_app_bypassing_bearer(self):
        file_app = _RecordingApp()
        mw, app = self._make_mw("thekey123", file_app=file_app)
        scope = _make_scope("GET", "/files/x")  # no auth header
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(file_app.called)
        self.assertFalse(app.called)

    def test_registered_route_dispatched_after_auth(self):
        from starlette.responses import PlainTextResponse
        called = {"flag": False}

        async def handler(request):
            called["flag"] = True
            return PlainTextResponse("tool")

        mw, app = self._make_mw("thekey123", routes={("GET", "/tool"): handler})
        scope = _make_scope("GET", "/tool", headers={"authorization": "Bearer thekey123"})
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(called["flag"])
        self.assertFalse(app.called)

    def test_ws_upgrade_dispatched_without_bearer(self):
        called = {"flag": False}

        async def ws_handler(scope, receive, send):
            called["flag"] = True

        mw, app = self._make_mw(
            "thekey123",
            public_routes={("WS", "/crews/*/ui"): ws_handler},
        )
        scope = _make_scope("GET", "/crews/abc/ui/x", scope_type="websocket")
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(called["flag"])
        self.assertFalse(app.called)

    def test_bot_report_grant_post_dispatched_without_bearer(self):
        """POST /internal/crews/{id}/bots/{role}/report-grant reaches its handler (security F1)."""
        from starlette.responses import PlainTextResponse
        called = {"flag": False}

        async def handler(request):
            called["flag"] = True
            return PlainTextResponse("ok")

        mw, app = self._make_mw(
            "thekey123",
            public_routes={("POST", "/internal/crews/*/bots/*/report-grant"): handler},
        )
        scope = _make_scope("POST", "/internal/crews/my-crew/bots/banshee/report-grant")
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(called["flag"], "handler must be reached without bearer key")
        self.assertFalse(app.called)

    def test_bot_reports_get_dispatched_without_bearer(self):
        """GET /internal/crews/{id}/bots/{role}/reports reaches its handler (security F1)."""
        from starlette.responses import PlainTextResponse
        called = {"flag": False}

        async def handler(request):
            called["flag"] = True
            return PlainTextResponse("[]")

        mw, app = self._make_mw(
            "thekey123",
            public_routes={("GET", "/internal/crews/*/bots/*/reports"): handler},
        )
        scope = _make_scope("GET", "/internal/crews/my-crew/bots/banshee/reports")
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(called["flag"], "handler must be reached without bearer key")
        self.assertFalse(app.called)

    def test_bot_report_grant_wrong_method_does_not_dispatch(self):
        """GET on the report-grant path does not reach the POST handler."""
        from starlette.responses import PlainTextResponse

        async def handler(request):
            return PlainTextResponse("should not reach")

        mw, app = self._make_mw(
            "thekey123",
            public_routes={("POST", "/internal/crews/*/bots/*/report-grant"): handler},
        )
        scope = _make_scope("GET", "/internal/crews/my-crew/bots/banshee/report-grant",
                            headers={"authorization": "Bearer thekey123"})
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        # Falls through to the authenticated app — the POST handler is not called
        self.assertTrue(app.called)


# ── SecurityHeadersMiddleware ─────────────────────────────────────────────────

class TestSecurityHeadersMiddleware(unittest.TestCase):
    def _make(self, enable_headers=True, enforce_redirect=False, csp_enforce=False,
              trusted_proxy_networks=None):
        from transport.auth import SecurityHeadersMiddleware
        app = _RecordingApp()
        mw = SecurityHeadersMiddleware(
            app,
            enable_headers=enable_headers,
            enforce_redirect=enforce_redirect,
            csp_enforce=csp_enforce,
            trusted_proxy_networks=trusted_proxy_networks,
        )
        return mw, app

    def test_security_headers_added(self):
        mw, app = self._make()
        scope = _make_scope("GET", "/mcp")
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        header_names = {k.lower() for k, _ in _headers_of(messages)}
        self.assertIn(b"x-content-type-options", header_names)
        self.assertTrue(
            any(k.lower().startswith(b"content-security-policy") for k, _ in _headers_of(messages))
        )

    def test_hsts_on_https_response(self):
        # TRN-389: verified proxy metadata (trusted peer + XFP) counts as HTTPS.
        mw, app = self._make(trusted_proxy_networks=_networks("10.0.0.0/8"))
        scope = _make_scope(
            "GET", "/mcp", headers={"x-forwarded-proto": "https"},
            client=("10.0.0.2", 1),
        )
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        hsts = [v for k, v in _headers_of(messages) if k.lower() == b"strict-transport-security"]
        self.assertEqual(len(hsts), 1)
        self.assertIn(b"max-age=", hsts[0])
        # max-age must be non-zero.
        self.assertNotIn(b"max-age=0", hsts[0])

    def test_hsts_absent_on_http_response(self):
        mw, app = self._make()
        scope = _make_scope("GET", "/mcp")  # plain HTTP
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        header_names = {k.lower() for k, _ in _headers_of(messages)}
        self.assertNotIn(b"strict-transport-security", header_names)

    def test_xfp_detection(self):
        # A verified proxy (socket peer inside a configured CIDR) forwards an
        # HTTPS request over HTTP — the scheme is recognised.
        mw, app = self._make(trusted_proxy_networks=_networks("10.0.0.0/8"))
        scope = _make_scope(
            "GET", "/mcp", headers={"x-forwarded-proto": "https"},
            scheme="http", client=("10.0.0.2", 1),
        )
        self.assertTrue(mw._is_https(scope))

    def test_untrusted_xfp_does_not_upgrade_scheme(self):
        # TRN-389: a direct plaintext peer's forwarded scheme is ignored.
        mw, app = self._make(trusted_proxy_networks=_networks("10.0.0.0/8"))
        scope = _make_scope(
            "GET", "/mcp", headers={"x-forwarded-proto": "https"},
            scheme="http", client=("203.0.113.9", 1),
        )
        self.assertFalse(mw._is_https(scope))

    def test_portal_scheme_metadata_without_trusted_cidrs(self):
        # TRN-389: standard Portal terminates TLS; the internal hop is HTTP and
        # no custom CIDRs are configured. Validated portal metadata still counts.
        mw, app = self._make()
        scope = _make_scope(
            "GET", "/mcp", headers={"x-ghostship-scheme": "https"},
            scheme="http", client=("10.0.0.2", 1),
        )
        scope["_ga_transport_secret_validated"] = True
        self.assertTrue(mw._is_https(scope))

    def test_portal_https_avoids_redirect_loop(self):
        # TRN-389: with enforce_redirect on, a verified HTTPS request over an
        # internal HTTP hop is served directly — never redirected back to HTTPS.
        mw, app = self._make(enforce_redirect=True)
        scope = _make_scope(
            "GET", "/dashboard/login", headers={"x-ghostship-scheme": "https"},
            scheme="http", client=("10.0.0.2", 1),
        )
        scope["_ga_transport_secret_validated"] = True
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertNotEqual(_status_of(messages), 301)
        self.assertTrue(app.called)
        hsts = [v for k, v in _headers_of(messages) if k.lower() == b"strict-transport-security"]
        self.assertEqual(len(hsts), 1)

    def test_untrusted_forwarded_scheme_still_redirected(self):
        # TRN-389: plaintext rules follow the actual connection — an untrusted
        # peer's forwarded HTTPS scheme does not suppress the 301.
        mw, app = self._make(enforce_redirect=True)
        scope = _make_scope(
            "GET", "/dashboard", headers={"host": "example.com", "x-forwarded-proto": "https"},
            scheme="http", client=("203.0.113.9", 1),
        )
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertEqual(_status_of(messages), 301)
        self.assertFalse(app.called)

    def test_enforce_redirect_sends_301(self):
        mw, app = self._make(enforce_redirect=True)
        scope = _make_scope("GET", "/dashboard", headers={"host": "example.com"})
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertEqual(_status_of(messages), 301)
        location = [v for k, v in _headers_of(messages) if k.lower() == b"location"]
        self.assertEqual(len(location), 1)
        self.assertTrue(location[0].startswith(b"https://"))
        self.assertFalse(app.called)

    def test_health_not_redirected(self):
        mw, app = self._make(enforce_redirect=True)
        scope = _make_scope("GET", "/health", headers={"host": "example.com"})
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(app.called)
        self.assertNotEqual(_status_of(messages), 301)

    def test_control_chars_stripped_from_redirect_target(self):
        mw, app = self._make(enforce_redirect=True)
        # Path containing CR/LF must not leak into the Location header.
        scope = _make_scope("GET", "/evil\r\nX-Injected: 1", headers={"host": "example.com"})
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        location = [v for k, v in _headers_of(messages) if k.lower() == b"location"]
        self.assertEqual(len(location), 1)
        self.assertNotIn(b"\r", location[0])
        self.assertNotIn(b"\n", location[0])

    def test_headers_disabled_when_flag_false(self):
        mw, app = self._make(enable_headers=False)
        scope = _make_scope("GET", "/mcp")
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(app.called)
        header_names = {k.lower() for k, _ in _headers_of(messages)}
        self.assertNotIn(b"x-content-type-options", header_names)

    def test_non_http_scope_passthrough(self):
        mw, app = self._make()
        scope = _make_scope("GET", "/ws", scope_type="websocket")
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertTrue(app.called)
        # The middleware injects no security headers on a non-HTTP scope: the
        # downstream app's own response passes through unwrapped.
        header_names = {k.lower() for k, _ in _headers_of(messages)}
        self.assertNotIn(b"x-content-type-options", header_names)


# ── Ingress trust stack (TRN-389 task 2.1) ────────────────────────────────────

class TestIngressTrustStack(unittest.TestCase):
    """Disposable stack: TransportSecret → SecurityHeaders → BearerAuth.

    Verifies the standard Portal route (validated secret + Portal-owned
    metadata, no custom CIDRs) and a configured custom proxy (trusted peer +
    XFF/XFP) retain their expected client address and scheme, while a direct
    untrusted peer falls back to the socket peer and the plaintext scheme.
    """

    def _stack(self, api_key="thekey123", trusted_proxy_networks=None, secret="s3cr3t"):
        from transport.auth import (
            BearerAuthMiddleware,
            SecurityHeadersMiddleware,
            TransportSecretMiddleware,
        )
        app = _RecordingApp()
        wrapped = BearerAuthMiddleware(
            app, api_key=api_key, trusted_proxy_networks=trusted_proxy_networks,
        )
        wrapped = SecurityHeadersMiddleware(
            wrapped,
            enforce_redirect=True,
            trusted_proxy_networks=trusted_proxy_networks,
        )
        wrapped = TransportSecretMiddleware(wrapped, transport_secret=secret)
        return wrapped, app

    def _request(self, mw, scope):
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        return messages

    def _header(self, messages, name):
        for k, v in _headers_of(messages):
            if k.lower() == name:
                return v
        return None

    def test_standard_portal_route_keeps_client_ip_and_https(self):
        # No custom CIDRs configured — Portal separation comes from the
        # validated secret channel alone.
        mw, app = self._stack(trusted_proxy_networks=None)
        scope = _make_scope(
            "GET", "/mcp",
            headers={
                "x-transport-token": "s3cr3t",
                "x-ghostship-client-ip": "198.51.100.23",
                "x-ghostship-scheme": "https",
                "authorization": "Bearer wrongkey",
            },
            client=("10.0.0.2", 5555),
        )
        with unittest.mock.patch("transport.auth._security.audit_auth_event") as audit:
            messages = self._request(mw, scope)
        # Denied (wrong key) — but attributed to the Portal client, not the peer.
        self.assertEqual(_status_of(messages), 401)
        self.assertEqual(audit.call_args.kwargs.get("source"), "198.51.100.23")
        # Verified HTTPS through the internal HTTP hop: HSTS present, no 301.
        self.assertNotEqual(_status_of(messages), 301)
        self.assertIsNotNone(self._header(messages, b"strict-transport-security"))
        self.assertFalse(app.called)

    def test_configured_custom_proxy_keeps_xff_and_scheme(self):
        mw, app = self._stack(trusted_proxy_networks=_networks("10.0.0.0/8"))
        scope = _make_scope(
            "GET", "/mcp",
            headers={
                "x-transport-token": "s3cr3t",
                "x-forwarded-for": "198.51.100.7, 10.0.0.3",
                "x-forwarded-proto": "https",
                "authorization": "Bearer wrongkey",
            },
            client=("10.0.0.2", 5555),
        )
        with unittest.mock.patch("transport.auth._security.audit_auth_event") as audit:
            messages = self._request(mw, scope)
        self.assertEqual(_status_of(messages), 401)
        self.assertEqual(audit.call_args.kwargs.get("source"), "198.51.100.7")
        self.assertIsNotNone(self._header(messages, b"strict-transport-security"))
        self.assertFalse(app.called)

    def test_direct_untrusted_peer_falls_back_to_peer_and_plaintext(self):
        mw, app = self._stack(trusted_proxy_networks=_networks("10.0.0.0/8"))
        scope = _make_scope(
            "GET", "/mcp",
            headers={
                "x-transport-token": "s3cr3t",
                "x-forwarded-for": "1.2.3.4",
                "x-forwarded-proto": "https",
                "x-ghostship-client-ip": "198.51.100.23",
                "x-ghostship-scheme": "https",
                "authorization": "Bearer wrongkey",
            },
            client=("203.0.113.9", 5555),
        )
        # No transport secret validation happened at the edge — but the stack
        # above validates the token itself. Simulate the unvalidated case by
        # running Bearer + SecurityHeaders directly.
        from transport.auth import BearerAuthMiddleware, SecurityHeadersMiddleware
        app2 = _RecordingApp()
        inner = BearerAuthMiddleware(
            app2, api_key="thekey123", trusted_proxy_networks=_networks("10.0.0.0/8"),
        )
        inner = SecurityHeadersMiddleware(
            inner, enforce_redirect=True, trusted_proxy_networks=_networks("10.0.0.0/8"),
        )
        with unittest.mock.patch("transport.auth._security.audit_auth_event") as audit:
            messages = self._request(inner, scope)
        # Plaintext rules follow the actual connection: the request is
        # redirected before the bearer layer ever sees it, so no denial audit
        # is emitted and no HSTS header is added.
        self.assertEqual(_status_of(messages), 301)
        self.assertFalse(audit.called)
        self.assertIsNone(self._header(messages, b"strict-transport-security"))
        self.assertFalse(app2.called)
        self.assertFalse(app.called)

    def test_missing_transport_token_rejected_before_anything_else(self):
        # Route authorization is preserved independently of forwarding identity.
        mw, app = self._stack()
        scope = _make_scope(
            "GET", "/mcp",
            headers={"x-ghostship-client-ip": "198.51.100.23"},
            client=("10.0.0.2", 5555),
        )
        messages = self._request(mw, scope)
        self.assertEqual(_status_of(messages), 401)
        self.assertFalse(app.called)
        self.assertNotIn("_ga_transport_secret_validated", scope)


# ── TRN-233: new route table tests ───────────────────────────────────────────


class TestTrn233RouteTable(unittest.TestCase):
    """TRN-233 task 3.1: old paths return 404, new paths get through bearer,
    and the rate-limit rule is widened to POST /login/*."""

    def _make_mw(self, api_key="testkey", routes=None, public_routes=None):
        from transport.auth import BearerAuthMiddleware
        app = _RecordingApp()
        mw = BearerAuthMiddleware(
            app, api_key=api_key,
            routes=routes or {},
            public_routes=public_routes or {},
        )
        return mw, app

    def _status(self, mw, method, path, key=None):
        headers = {}
        if key:
            headers["authorization"] = f"Bearer {key}"
        scope = _make_scope(method, path, headers=headers)
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        start = next((m for m in messages if m["type"] == "http.response.start"), None)
        return start["status"] if start else None

    def test_old_bare_login_post_returns_404_via_mcp_app(self):
        """POST /login is not in the new route table; falls through to MCP app.
        BearerAuthMiddleware dispatches to the inner app (which in our test is
        _RecordingApp, which records the call without setting a status —
        effectively a 200). The key thing is it is NOT in the routes dict,
        so the route dispatch doesn't call any login handler. We verify 401
        when bearer is wrong (since no route matches and MCP app requires bearer).
        """
        mw, app = self._make_mw(api_key="testkey123", routes={})
        # No route registered for POST /login → falls to MCP app after bearer check
        status = self._status(mw, "POST", "/login", key=None)
        # Without bearer key and with api_key set → 401
        self.assertEqual(status, 401)

    def test_old_bare_logout_post_not_registered(self):
        mw, app = self._make_mw(api_key="testkey123", routes={})
        status = self._status(mw, "POST", "/logout", key=None)
        self.assertEqual(status, 401)

    def test_old_login_claude_not_registered(self):
        mw, app = self._make_mw(api_key="testkey123", routes={})
        status = self._status(mw, "POST", "/login/claude", key=None)
        self.assertEqual(status, 401)

    def test_old_login_claude_code_not_registered(self):
        mw, app = self._make_mw(api_key="testkey123", routes={})
        status = self._status(mw, "POST", "/login/claude/code", key=None)
        self.assertEqual(status, 401)

    def test_old_login_codex_not_registered(self):
        mw, app = self._make_mw(api_key="testkey123", routes={})
        status = self._status(mw, "POST", "/login/codex", key=None)
        self.assertEqual(status, 401)

    def test_new_login_kiro_get_registered(self):
        """GET /login/kiro with valid bearer is dispatched to the registered handler."""
        from starlette.responses import JSONResponse
        called = {"flag": False}

        async def handler(request):
            called["flag"] = True
            return JSONResponse({"ok": True})

        mw, app = self._make_mw(api_key="testkey", routes={("GET", "/login/kiro"): handler})
        status = self._status(mw, "GET", "/login/kiro", key="testkey")
        self.assertTrue(called["flag"])

    def test_new_login_claude_api_key_registered(self):
        from starlette.responses import JSONResponse
        called = {"flag": False}

        async def handler(request):
            called["flag"] = True
            return JSONResponse({"ok": True})

        mw, app = self._make_mw(api_key="testkey", routes={("POST", "/login/claude/api-key"): handler})
        status = self._status(mw, "POST", "/login/claude/api-key", key="testkey")
        self.assertTrue(called["flag"])

    def test_new_logout_kiro_registered(self):
        from starlette.responses import JSONResponse
        called = {"flag": False}

        async def handler(request):
            called["flag"] = True
            return JSONResponse({"ok": True})

        mw, app = self._make_mw(api_key="testkey", routes={("POST", "/logout/kiro"): handler})
        status = self._status(mw, "POST", "/logout/kiro", key="testkey")
        self.assertTrue(called["flag"])

    def test_new_route_without_bearer_returns_401(self):
        """New routes require bearer auth — no bearer → 401."""
        from starlette.responses import JSONResponse

        async def handler(request):
            return JSONResponse({"ok": True})

        mw, app = self._make_mw(api_key="testkey", routes={("GET", "/login/kiro"): handler})
        status = self._status(mw, "GET", "/login/kiro", key=None)
        self.assertEqual(status, 401)

    def test_new_route_wrong_bearer_returns_401(self):
        from starlette.responses import JSONResponse

        async def handler(request):
            return JSONResponse({"ok": True})

        mw, app = self._make_mw(api_key="testkey", routes={("GET", "/login/kiro"): handler})
        status = self._status(mw, "GET", "/login/kiro", key="wrongkey")
        self.assertEqual(status, 401)


class TestTrn233RateLimit(unittest.TestCase):
    """TRN-233 task 3.1: rate limit widened to POST /login/*."""

    def _limiter(self, max_requests=5):
        from transport.security import RateLimiter
        class _CapLimiter(RateLimiter):
            def __init__(self, *a, **kw):
                super().__init__(*a, **kw)
                self.recorded = []
            def record(self, key):
                self.recorded.append(key)
                return True
        return _CapLimiter(max_requests=max_requests, window_secs=60)

    def _make_middleware(self, limiters):
        from transport.auth import RateLimitMiddleware
        app = _RecordingApp()
        mw = RateLimitMiddleware(app, limiters=limiters, api_key="testkey")
        return mw, app

    def test_login_kiro_builder_id_matches_login_post(self):
        """POST /login/kiro/builder-id is subject to the login_post rate limit."""
        limiter = self._limiter(max_requests=5)
        mw, app = self._make_middleware({"login_post": limiter})
        _run(mw(_make_scope("POST", "/login/kiro/builder-id", client=("5.5.5.5", 1)), _receive, _collect_send()[1]))
        self.assertTrue(limiter.recorded)

    def test_login_claude_oauth_matches_login_post(self):
        limiter = self._limiter(max_requests=5)
        mw, app = self._make_middleware({"login_post": limiter})
        _run(mw(_make_scope("POST", "/login/claude/oauth", client=("5.5.5.6", 1)), _receive, _collect_send()[1]))
        self.assertTrue(limiter.recorded)

    def test_login_kiro_get_matches_login_get(self):
        limiter = self._limiter(max_requests=5)
        mw, app = self._make_middleware({"login_get": limiter})
        _run(mw(_make_scope("GET", "/login/kiro", client=("5.5.5.7", 1)), _receive, _collect_send()[1]))
        self.assertTrue(limiter.recorded)

    def test_logout_not_rate_limited_by_login_limiter(self):
        """POST /logout/kiro is not subject to the login rate limit."""
        limiter = self._limiter(max_requests=5)
        mw, app = self._make_middleware({"login_post": limiter})
        _run(mw(_make_scope("POST", "/logout/kiro", client=("5.5.5.8", 1)), _receive, _collect_send()[1]))
        # /logout is not /login/* — should not match login_post
        self.assertFalse(limiter.recorded)


# ── Bearer throttle configuration (TRN-391 1.3) ───────────────────────────────

class TestBearerThrottleConfiguration(unittest.TestCase):
    """GA_BEARER_THROTTLE_* environment overrides: defaults, valid values,
    and invalid fallback with a naming WARNING."""

    def test_defaults_when_env_absent(self):
        from transport.auth import _parse_bearer_throttle_var
        with unittest.mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(_parse_bearer_throttle_var("GA_BEARER_THROTTLE_MAX_FAILURES", 10), 10)
            self.assertEqual(_parse_bearer_throttle_var("GA_BEARER_THROTTLE_WINDOW_SECS", 300), 300)

    def test_valid_overrides_are_applied(self):
        from transport.auth import _parse_bearer_throttle_var
        env = {"GA_BEARER_THROTTLE_MAX_FAILURES": "3", "GA_BEARER_THROTTLE_WINDOW_SECS": "42"}
        with unittest.mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(_parse_bearer_throttle_var("GA_BEARER_THROTTLE_MAX_FAILURES", 10), 3)
            self.assertEqual(_parse_bearer_throttle_var("GA_BEARER_THROTTLE_WINDOW_SECS", 300), 42)

    def test_invalid_values_fall_back_with_naming_warning(self):
        from transport.auth import _parse_bearer_throttle_var
        for name, default in (
            ("GA_BEARER_THROTTLE_MAX_FAILURES", 10),
            ("GA_BEARER_THROTTLE_WINDOW_SECS", 300),
        ):
            for raw in ("notanumber", "0", "-5", ""):
                env = {} if raw == "" else {name: raw}
                with self.subTest(name=name, raw=raw):
                    with unittest.mock.patch.dict(os.environ, env, clear=True):
                        if raw == "":
                            # Empty env means "unset" — default without a warning.
                            self.assertEqual(_parse_bearer_throttle_var(name, default), default)
                        else:
                            with self.assertLogs("transport.server", level="WARNING") as captured:
                                value = _parse_bearer_throttle_var(name, default)
                            self.assertEqual(value, default)
                            self.assertIn(name, captured.output[0])

    def test_middleware_reads_env_overrides_at_construction(self):
        from transport.auth import BearerAuthMiddleware
        env = {"GA_BEARER_THROTTLE_MAX_FAILURES": "2", "GA_BEARER_THROTTLE_WINDOW_SECS": "60"}
        with unittest.mock.patch.dict(os.environ, env, clear=True):
            mw = BearerAuthMiddleware(_RecordingApp(), api_key="thekey123")
        self.assertEqual(mw._bearer_throttle.max_failures, 2)
        self.assertEqual(mw._bearer_throttle.window_secs, 60.0)

    def test_env_override_changes_lockout_threshold(self):
        """End-to-end config effect: with the override set, the 3rd failure
        (max=2) is throttled instead of the 11th (default max=10)."""
        from transport.auth import BearerAuthMiddleware
        env = {"GA_BEARER_THROTTLE_MAX_FAILURES": "2", "GA_BEARER_THROTTLE_WINDOW_SECS": "300"}
        with unittest.mock.patch.dict(os.environ, env, clear=True):
            mw = BearerAuthMiddleware(_RecordingApp(), api_key="thekey123")
        for _ in range(2):
            scope = _make_scope("GET", "/mcp", headers={"authorization": "Bearer wrong"},
                                client=("9.9.9.9", 1))
            messages, send = _collect_send()
            _run(mw(scope, _receive, send))
            self.assertEqual(_status_of(messages), 401)
        scope = _make_scope("GET", "/mcp", headers={"authorization": "Bearer wrong"},
                            client=("9.9.9.9", 1))
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        self.assertEqual(_status_of(messages), 429)


# ── BearerAuthMiddleware — throttle behaviour (TRN-291) ──────────────────────

class TestBearerThrottle(unittest.TestCase):
    """TRN-291 H-5: bearer auth failure throttle wired to BearerAuthMiddleware."""

    def _make_mw(self, api_key, max_failures=3, window_secs=300):
        """Return a BearerAuthMiddleware with a small throttle for testing."""
        from transport.auth import BearerAuthMiddleware
        from transport.security import Throttle
        app = _RecordingApp()
        mw = BearerAuthMiddleware(app, api_key=api_key)
        # Replace the throttle with a tight one so tests don't need many requests.
        mw._bearer_throttle = Throttle(max_failures=max_failures, window_secs=float(window_secs))
        return mw, app

    # ── Test: throttle is inactive when api_key is empty ─────────────────────

    def test_throttle_inactive_when_api_key_empty(self):
        """No-auth mode: throttle is never consulted."""
        mw, app = self._make_mw("", max_failures=1)
        # Lock the throttle manually so it would fire if consulted.
        for _ in range(2):
            mw._bearer_throttle.record_failure("bearer", "127.0.0.1")
        scope = _make_scope("GET", "/mcp", client=("127.0.0.1", 1))
        messages, send = _collect_send()
        _run(mw(scope, _receive, send))
        # With api_key="" the middleware passes through to the downstream app —
        # not 429 (throttled) and not 401 (auth rejected).
        self.assertTrue(app.called)
        status = _status_of(messages)
        self.assertNotEqual(status, 429)
        self.assertNotEqual(status, 401)

    # ── Test: within-limit failures return 401 ────────────────────────────────

    def test_within_limit_failures_return_401(self):
        """Fewer than max_failures wrong-token requests return 401, not 429."""
        mw, app = self._make_mw("correctkey", max_failures=3)
        for _ in range(2):  # 2 < max_failures=3
            messages, send = _collect_send()
            _run(mw(
                _make_scope("GET", "/mcp",
                            headers={"authorization": "Bearer wrongtoken"},
                            client=("1.2.3.4", 1)),
                _receive, send,
            ))
            self.assertEqual(_status_of(messages), 401)

    # ── Test: throttle triggers 429 after max_failures ────────────────────────

    def test_throttle_triggers_429_after_max_failures(self):
        """After max_failures failures the next attempt returns 429 + Retry-After."""
        mw, app = self._make_mw("correctkey", max_failures=3, window_secs=60)
        # Exhaust the limit.
        for _ in range(3):
            _run(mw(
                _make_scope("GET", "/mcp",
                            headers={"authorization": "Bearer wrongtoken"},
                            client=("1.2.3.4", 2)),
                _receive, _collect_send()[1],
            ))
        # Next request: locked out → 429.
        messages, send = _collect_send()
        _run(mw(
            _make_scope("GET", "/mcp",
                        headers={"authorization": "Bearer wrongtoken"},
                        client=("1.2.3.4", 2)),
            _receive, send,
        ))
        self.assertFalse(app.called)
        self.assertEqual(_status_of(messages), 429)
        header_names = {k.lower() for k, _ in _headers_of(messages)}
        self.assertIn(b"retry-after", header_names)
        # Body should mention rate limiting, not just auth failure.
        body_parts = [m.get("body", b"") for m in messages if m.get("type") == "http.response.body"]
        body = b"".join(body_parts).lower()
        self.assertTrue(b"rate" in body or b"too many" in body or b"attempts" in body)

    # ── Test: valid token resets throttle ─────────────────────────────────────

    def test_valid_token_resets_throttle(self):
        """After max_failures-1 failures, a correct token succeeds and resets the counter."""
        mw, app = self._make_mw("correctkey", max_failures=3)
        # Two wrong-token requests (max_failures-1=2).
        for _ in range(2):
            _run(mw(
                _make_scope("GET", "/mcp",
                            headers={"authorization": "Bearer wrongtoken"},
                            client=("1.2.3.4", 3)),
                _receive, _collect_send()[1],
            ))
        # Correct token — should succeed (200) and reset the throttle.
        app.called = False
        messages, send = _collect_send()
        _run(mw(
            _make_scope("GET", "/mcp",
                        headers={"authorization": "Bearer correctkey"},
                        client=("1.2.3.4", 3)),
            _receive, send,
        ))
        self.assertTrue(app.called)

        # Subsequent wrong-token request should return 401 (not 429),
        # proving record_success cleared the counter.
        app.called = False
        messages, send = _collect_send()
        _run(mw(
            _make_scope("GET", "/mcp",
                        headers={"authorization": "Bearer wrongtoken"},
                        client=("1.2.3.4", 3)),
            _receive, send,
        ))
        self.assertFalse(app.called)
        self.assertEqual(_status_of(messages), 401)

    # ── Test: throttle keys on source IP ──────────────────────────────────────

    def test_throttle_keys_on_source_ip(self):
        """Failures from IP A do not affect requests from IP B."""
        mw, app = self._make_mw("correctkey", max_failures=2)
        # Exhaust limit for IP A.
        for _ in range(2):
            _run(mw(
                _make_scope("GET", "/mcp",
                            headers={"authorization": "Bearer wrongtoken"},
                            client=("10.0.0.1", 1)),
                _receive, _collect_send()[1],
            ))
        # IP A is locked out.
        messages_a, send_a = _collect_send()
        _run(mw(
            _make_scope("GET", "/mcp",
                        headers={"authorization": "Bearer wrongtoken"},
                        client=("10.0.0.1", 1)),
            _receive, send_a,
        ))
        self.assertEqual(_status_of(messages_a), 429)

        # IP B: should still return 401 (not 429) on a bad token.
        messages_b, send_b = _collect_send()
        app.called = False
        _run(mw(
            _make_scope("GET", "/mcp",
                        headers={"authorization": "Bearer wrongtoken"},
                        client=("10.0.0.2", 1)),
            _receive, send_b,
        ))
        self.assertEqual(_status_of(messages_b), 401)

    # ── Test: Retry-After value matches window ────────────────────────────────

    def test_retry_after_value_matches_window(self):
        """The Retry-After header value is the integer ceiling of window_secs."""
        window = 120
        mw, app = self._make_mw("correctkey", max_failures=1, window_secs=window)
        # One wrong request locks the throttle (max_failures=1).
        _run(mw(
            _make_scope("GET", "/mcp",
                        headers={"authorization": "Bearer wrongtoken"},
                        client=("9.9.9.9", 1)),
            _receive, _collect_send()[1],
        ))
        # Second request: locked → 429.
        messages, send = _collect_send()
        _run(mw(
            _make_scope("GET", "/mcp",
                        headers={"authorization": "Bearer wrongtoken"},
                        client=("9.9.9.9", 1)),
            _receive, send,
        ))
        self.assertEqual(_status_of(messages), 429)
        retry_after_vals = [
            v for k, v in _headers_of(messages) if k.lower() == b"retry-after"
        ]
        self.assertEqual(len(retry_after_vals), 1)
        self.assertEqual(retry_after_vals[0], str(window).encode("latin-1"))

    # ── Test: throttle is per-instance ────────────────────────────────────────

    def test_throttle_is_per_instance(self):
        """Two separate BearerAuthMiddleware instances share no throttle state."""
        from transport.auth import BearerAuthMiddleware
        from transport.security import Throttle
        app1 = _RecordingApp()
        mw1 = BearerAuthMiddleware(app1, api_key="mykey")
        mw1._bearer_throttle = Throttle(max_failures=2, window_secs=300.0)

        app2 = _RecordingApp()
        mw2 = BearerAuthMiddleware(app2, api_key="mykey")
        mw2._bearer_throttle = Throttle(max_failures=2, window_secs=300.0)

        scope = _make_scope("GET", "/mcp",
                            headers={"authorization": "Bearer wrongtoken"},
                            client=("5.5.5.5", 1))

        # Exhaust mw1's throttle from same IP.
        for _ in range(2):
            _run(mw1(scope, _receive, _collect_send()[1]))

        # mw1 is now locked at that IP.
        messages1, send1 = _collect_send()
        _run(mw1(scope, _receive, send1))
        self.assertEqual(_status_of(messages1), 429)

        # mw2's throttle is fresh — same IP gets 401, not 429.
        messages2, send2 = _collect_send()
        _run(mw2(scope, _receive, send2))
        self.assertEqual(_status_of(messages2), 401)


if __name__ == "__main__":
    unittest.main()
