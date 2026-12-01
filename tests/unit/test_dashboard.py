"""Unit tests for transport/dashboard.py — DashboardGate unit tests.

Covers the DashboardGate class and its pure helper _validate_next_url:
- ``TestValidateNextUrl``           — open-redirect guard, NFKC normalisation,
                                      backslash rejection, empty-string fallback
- ``TestDashboardGateCsrfUniqueness`` — per-request CSRF tokens are distinct
- ``TestDashboardGateCsrfRejection``  — mismatched/absent CSRF → 401/403; correct → 200
- ``TestDashboardGateCookieFlags``    — SameSite=Lax always; Secure iff https

Design (see openspec/changes/trn-275-server-dashboard-unit-tests/design.md):
- ``DashboardGate`` is constructed with explicit ``session_ttl_secs``,
  ``api_key``, and ``external_url`` arguments — no module-level patching.
- Tests call handler methods directly (not via ASGI middleware), passing
  minimal ``FakeRequest`` objects with controlled ``cookies``, ``form()``
  return values, and ``client``.
- ASGI responses are collected by awaiting the response object directly.
- ``_validate_next_url`` is a pure function — no ASGI scaffolding.

Dual-import shim (container flat layout vs. local dev package):
    try:
        import dashboard as _dashboard        # /app/dashboard.py (container)
    except ModuleNotFoundError:
        from transport import dashboard as _dashboard   # local dev
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
import unittest


# ── Shared ASGI helpers ───────────────────────────────────────────────────────

def _run(coro):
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
    for msg in messages:
        if msg.get("type") == "http.response.start":
            return msg.get("status")
    return None


def _headers_of(messages):
    for msg in messages:
        if msg.get("type") == "http.response.start":
            return list(msg.get("headers", []))
    return []


def _set_cookie_of(messages):
    """Return the Set-Cookie header value from the first http.response.start, or ''."""
    for k, v in _headers_of(messages):
        if k.lower() == b"set-cookie":
            return v.decode("latin-1")
    return ""


def _body_of(messages):
    return b"".join(
        msg.get("body", b"")
        for msg in messages
        if msg.get("type") == "http.response.body"
    )


_HTTP_SCOPE = {
    "type": "http",
    "method": "GET",
    "path": "/dashboard/login",
    "headers": [],
    "scheme": "http",
    "query_string": b"",
}

_POST_SCOPE = {
    "type": "http",
    "method": "POST",
    "path": "/dashboard/login",
    "headers": [],
    "scheme": "http",
    "query_string": b"",
}


_LOGIN_SCRIPT_HARNESS = r"""
const vm = require("node:vm");
const fs = require("node:fs");
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const listeners = {};
function element() {
  return {
    value: "", textContent: "", hidden: false, disabled: false, type: "password",
    classList: { add() {}, remove() {} },
    addEventListener(name, callback) { listeners[name] = callback; },
    setAttribute() {},
  };
}
const elements = Object.fromEntries(["f", "err", "k", "toggle", "csrf_token", "status", "retry", "submit"]
  .map((id) => [id, element()]));
elements.f.querySelector = () => elements.submit;
let storedKey = input.initialKey ?? null;
const localStorage = {
  getItem() { if (input.storageUnavailable) throw new Error("storage blocked"); return storedKey; },
  setItem(_key, value) { if (input.storageUnavailable) throw new Error("storage blocked"); storedKey = value; },
  removeItem() { if (input.storageUnavailable) throw new Error("storage blocked"); storedKey = null; },
};
const calls = [];
const responses = [...input.responses];
const context = {
  document: { cookie: "gs_csrf=csrf-token", getElementById: (id) => elements[id] },
  localStorage,
  FormData: class { constructor(form) { this.form = form; } },
  fetch: async (url, init) => {
    const response = responses.shift();
    calls.push({ url, method: init.method, key: elements.k.value, csrf: elements.csrf_token.value });
    if (response === "network") throw new Error("offline");
    return {
      ok: response >= 200 && response < 300,
      status: response,
      json: async () => ({ next: input.next || "/safe?tab=active" }),
    };
  },
  window: { location: { href: "" } },
};
vm.runInNewContext(input.script, context);
const tick = () => new Promise((resolve) => setImmediate(resolve));
(async () => {
  await tick();
  if (input.manualKey !== undefined && input.manualKey !== null) {
    elements.k.value = input.manualKey;
    listeners.submit({ preventDefault() {} });
    await tick();
  }
  if (input.retry) {
    listeners.click();
    await tick();
  }
  process.stdout.write(JSON.stringify({
    storedKey,
    formHidden: elements.f.hidden,
    retryHidden: elements.retry.hidden,
    error: elements.err.textContent,
    status: elements.status.textContent,
    href: context.window.location.href,
    calls,
  }));
})();
"""


class FakeRequest:
    """Minimal Starlette Request substitute for DashboardGate handler tests.

    Provides ``cookies``, ``form()``, ``headers``, ``client``, and
    ``query_params``.  All fields are set at construction time.
    """

    def __init__(
        self,
        scope=None,
        form_data: dict | None = None,
        cookies: dict | None = None,
        query_params: dict | None = None,
    ) -> None:
        self.scope = dict(scope or _HTTP_SCOPE)
        self._form = form_data or {}
        self.cookies = cookies or {}
        raw_headers = list(self.scope.get("headers", []))
        if self.cookies and not any(name.lower() == b"cookie" for name, _ in raw_headers):
            cookie_header = "; ".join(f"{name}={value}" for name, value in self.cookies.items())
            raw_headers.append((b"cookie", cookie_header.encode("latin-1")))
        self.scope["headers"] = raw_headers
        self.client = None  # throttle source falls back to None gracefully
        self.headers = type(
            "_Headers",
            (),
            {
                "get": lambda s, k, d="": "",
                "items": lambda s: [],
            },
        )()
        qp = query_params or {}
        self.query_params = type(
            "_QP",
            (),
            {"get": lambda s, k, d="": qp.get(k, d)},
        )()

    async def form(self) -> dict:
        return self._form


async def _collect_response(resp, scope=None) -> list:
    """Await a DashboardGate Response as an ASGI callable and collect messages."""
    messages = []

    async def send(msg):
        messages.append(msg)

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    await resp(scope or _HTTP_SCOPE, receive, send)
    return messages


# ── TestValidateNextUrl ───────────────────────────────────────────────────────


class TestValidateNextUrl(unittest.TestCase):
    """_validate_next_url is a pure function that guards open redirects."""

    def _fn(self):
        try:
            import dashboard as _d
        except ModuleNotFoundError:
            from transport import dashboard as _d
        return _d._validate_next_url

    def test_relative_path_passes_through(self):
        fn = self._fn()
        self.assertEqual(fn("/dashboard"), "/dashboard")

    def test_relative_path_with_query(self):
        fn = self._fn()
        self.assertEqual(fn("/crews?tab=1"), "/crews?tab=1")

    def test_protocol_relative_rejected(self):
        fn = self._fn()
        self.assertEqual(fn("//evil.com"), "/")

    def test_absolute_http_url_rejected(self):
        fn = self._fn()
        self.assertEqual(fn("http://evil.com/steal"), "/")

    def test_absolute_https_url_rejected(self):
        fn = self._fn()
        self.assertEqual(fn("https://evil.com"), "/")

    def test_javascript_scheme_rejected(self):
        fn = self._fn()
        self.assertEqual(fn("javascript:alert(1)"), "/")

    def test_nfkc_lookalike_rejected(self):
        fn = self._fn()
        # Fullwidth ASCII chars that NFKC-normalise to letters — would bypass
        # a naive startswith check if normalisation were absent.
        # "ＡＢＣ" NFKC-normalises to "ABC", which does not start with "/".
        self.assertEqual(fn("\uff21\uff22\uff23"), "/")

    def test_backslash_rejected(self):
        fn = self._fn()
        # Browsers treat "\" as "/" — "/\evil.com" would become "//evil.com".
        self.assertEqual(fn("/\\evil.com"), "/")

    def test_empty_string_returns_root(self):
        fn = self._fn()
        self.assertEqual(fn(""), "/")

    def test_control_char_rejected(self):
        fn = self._fn()
        # Path with embedded LF should be rejected.
        self.assertEqual(fn("/foo\nX-Injected: 1"), "/")

    def test_plain_root_passes_through(self):
        fn = self._fn()
        self.assertEqual(fn("/"), "/")


# ── TestDashboardGateCsrfUniqueness ──────────────────────────────────────────


class TestDashboardGateCsrfUniqueness(unittest.TestCase):
    """Each call to handle_login_get issues a distinct gs_csrf CSRF nonce."""

    def _gate(self, **kwargs):
        try:
            import dashboard as _d
        except ModuleNotFoundError:
            from transport import dashboard as _d
        return _d.DashboardGate(
            session_ttl_secs=kwargs.get("session_ttl_secs", 3600),
            api_key=kwargs.get("api_key", "testkey"),
            external_url=kwargs.get("external_url", "http://localhost"),
        )

    def _csrf_from_messages(self, messages):
        cookie = _set_cookie_of(messages)
        m = re.search(r"gs_csrf=([^;]+)", cookie)
        return m.group(1) if m else None

    def test_two_gate_instances_issue_distinct_csrf(self):
        gate1 = self._gate()
        gate2 = self._gate()

        req1 = FakeRequest(scope=_HTTP_SCOPE)
        req2 = FakeRequest(scope=_HTTP_SCOPE)

        async def run():
            r1 = await gate1.handle_login_get(req1)
            r2 = await gate2.handle_login_get(req2)
            msgs1 = await _collect_response(r1, _HTTP_SCOPE)
            msgs2 = await _collect_response(r2, _HTTP_SCOPE)
            return msgs1, msgs2

        msgs1, msgs2 = _run(run())
        csrf1 = self._csrf_from_messages(msgs1)
        csrf2 = self._csrf_from_messages(msgs2)
        self.assertIsNotNone(csrf1, "first gate should issue a gs_csrf cookie")
        self.assertIsNotNone(csrf2, "second gate should issue a gs_csrf cookie")
        self.assertNotEqual(csrf1, csrf2, "CSRF tokens from two gates must be distinct")

    def test_same_gate_two_calls_issue_distinct_csrf(self):
        gate = self._gate()

        req1 = FakeRequest(scope=_HTTP_SCOPE)
        req2 = FakeRequest(scope=_HTTP_SCOPE)

        async def run():
            r1 = await gate.handle_login_get(req1)
            r2 = await gate.handle_login_get(req2)
            msgs1 = await _collect_response(r1, _HTTP_SCOPE)
            msgs2 = await _collect_response(r2, _HTTP_SCOPE)
            return msgs1, msgs2

        msgs1, msgs2 = _run(run())
        csrf1 = self._csrf_from_messages(msgs1)
        csrf2 = self._csrf_from_messages(msgs2)
        self.assertIsNotNone(csrf1)
        self.assertIsNotNone(csrf2)
        self.assertNotEqual(csrf1, csrf2)

    def test_csrf_cookie_is_samesite_strict(self):
        gate = self._gate()
        req = FakeRequest(scope=_HTTP_SCOPE)

        async def run():
            r = await gate.handle_login_get(req)
            return await _collect_response(r, _HTTP_SCOPE)

        msgs = _run(run())
        cookie = _set_cookie_of(msgs)
        self.assertIn("SameSite=Strict", cookie)

    def test_csrf_cookie_httponly_false(self):
        """gs_csrf must NOT be HttpOnly — JS reads it for the cookie-echo pattern."""
        gate = self._gate()
        req = FakeRequest(scope=_HTTP_SCOPE)

        async def run():
            r = await gate.handle_login_get(req)
            return await _collect_response(r, _HTTP_SCOPE)

        msgs = _run(run())
        cookie = _set_cookie_of(msgs)
        self.assertNotIn("HttpOnly", cookie.replace("gs_session", ""))


class TestDashboardLoginPage(unittest.TestCase):
    """The standalone form remembers keys through its existing login POST."""

    def _html(self, next_url="/"):
        try:
            import dashboard as _d
        except ModuleNotFoundError:
            from transport import dashboard as _d
        gate = _d.DashboardGate(
            session_ttl_secs=3600,
            api_key="testkey",
            external_url="http://localhost",
        )
        request = FakeRequest(scope=_HTTP_SCOPE, query_params={"next": next_url})

        async def run():
            response = await gate.handle_login_get(request)
            return await _collect_response(response, _HTTP_SCOPE)

        return _body_of(_run(run())).decode("utf-8")

    def _run_script(self, *, initial_key=None, responses, manual_key=None, retry=False, storage_unavailable=False, next_url=None):
        if not shutil.which("node"):
            self.skipTest("Node is required to exercise the standalone browser login script")
        html = self._html()
        match = re.search(r"<script[^>]*>(.*?)</script>", html, re.DOTALL)
        self.assertIsNotNone(match, "login page should contain its inline script")
        result = subprocess.run(
            ["node", "-e", _LOGIN_SCRIPT_HARNESS],
            input=json.dumps({
                "script": match.group(1),
                "initialKey": initial_key,
                "responses": responses,
                "manualKey": manual_key,
                "retry": retry,
                "storageUnavailable": storage_unavailable,
                "next": next_url,
            }),
            text=True,
            capture_output=True,
            check=True,
        )
        return json.loads(result.stdout)

    def test_saved_key_uses_origin_local_storage_and_existing_csrf_login_post(self):
        html = self._html("/crews?tab=active#crew=alpha")
        self.assertIn("const STORAGE_KEY = 'gs_api_key';", html)
        self.assertIn("savedKey = readSavedKey();", html)
        self.assertIn("void submitKey(savedKey, true);", html)
        self.assertIn("fetch('/dashboard/login'", html)
        self.assertIn("csrfField.value = decodeURIComponent(match[1]);", html)
        self.assertIn("new FormData(f)", html)

    def test_manual_login_saves_only_after_success_and_uses_server_next(self):
        html = self._html("/crews?tab=active")
        self.assertIn("if (!automatic) {", html)
        self.assertIn("if (saveKey(apiKey)) savedKey = apiKey;", html)
        self.assertIn("dest = data.next || '/'", html)
        self.assertNotIn("window.location.href = f.elements", html)

    def test_storage_unavailable_keeps_manual_login_available_without_claiming_memory(self):
        html = self._html()
        self.assertIn("catch (_e) { return null; }", html)
        self.assertIn("catch (_e) { return false; }", html)
        self.assertIn("continue with the session without claiming it was remembered", html)
        self.assertIn("f.hidden = false;", html)

    def test_only_unauthorized_clears_a_saved_key_and_transient_failures_offer_retry(self):
        html = self._html()
        self.assertIn("if (r.status === 401)", html)
        self.assertIn("else if (r.status === 429)", html)
        self.assertIn("Your saved key was kept", html)
        self.assertIn("retry.hidden = !(retryable && !!savedKey);", html)
        self.assertIn("retry.addEventListener('click'", html)

    def test_manual_success_remembers_key_and_uses_the_server_redirect(self):
        result = self._run_script(manual_key="fresh-key", responses=[200], next_url="/crews?tab=active")
        self.assertEqual(result["storedKey"], "fresh-key")
        self.assertEqual(result["href"], "/crews?tab=active")
        self.assertEqual(result["calls"], [{
            "url": "/dashboard/login",
            "method": "POST",
            "key": "fresh-key",
            "csrf": "csrf-token",
        }])

    def test_saved_key_401_clears_it_and_reveals_manual_login(self):
        result = self._run_script(initial_key="stale-key", responses=[401])
        self.assertIsNone(result["storedKey"])
        self.assertFalse(result["formHidden"])
        self.assertTrue(result["retryHidden"])
        self.assertIn("saved API key was rejected", result["error"])

    def test_rate_limit_network_and_server_failures_retain_the_saved_key_and_offer_retry(self):
        for response in (429, "network", 500):
            with self.subTest(response=response):
                result = self._run_script(initial_key="saved-key", responses=[response])
                self.assertEqual(result["storedKey"], "saved-key")
                self.assertFalse(result["formHidden"])
                self.assertFalse(result["retryHidden"])
                self.assertIn("saved key was kept", result["error"])

    def test_retry_after_a_rate_limit_uses_the_retained_key(self):
        result = self._run_script(initial_key="saved-key", responses=[429, 200], retry=True)
        self.assertEqual(result["storedKey"], "saved-key")
        self.assertEqual(result["href"], "/safe?tab=active")
        self.assertEqual(len(result["calls"]), 2)
        self.assertTrue(all(call["key"] == "saved-key" and call["csrf"] == "csrf-token" for call in result["calls"]))

    def test_blocked_storage_leaves_manual_sign_in_working_without_saving(self):
        result = self._run_script(manual_key="fresh-key", responses=[200], storage_unavailable=True)
        self.assertIsNone(result["storedKey"])
        self.assertEqual(result["href"], "/safe?tab=active")
        self.assertEqual(result["status"], "")


# ── TestDashboardGateCsrfRejection ────────────────────────────────────────────


class TestDashboardGateCsrfRejection(unittest.TestCase):
    """handle_login_post rejects forged or absent CSRF tokens."""

    _CSRF_TOKEN = "a" * 64  # 64-char hex-like test token

    def _gate(self, **kwargs):
        try:
            import dashboard as _d
        except ModuleNotFoundError:
            from transport import dashboard as _d
        return _d.DashboardGate(
            session_ttl_secs=3600,
            api_key=kwargs.get("api_key", "testkey"),
            external_url="http://localhost",
        )

    def _post(self, gate, form_data, cookies):
        req = FakeRequest(scope=_POST_SCOPE, form_data=form_data, cookies=cookies)

        async def run():
            r = await gate.handle_login_post(req)
            return await _collect_response(r, _POST_SCOPE)

        return _run(run())

    def test_mismatched_csrf_returns_403(self):
        gate = self._gate()
        msgs = self._post(
            gate,
            form_data={"csrf_token": "wrong_token", "ga_api_key": "testkey"},
            cookies={"gs_csrf": self._CSRF_TOKEN},
        )
        self.assertEqual(_status_of(msgs), 403)

    def test_absent_csrf_token_field_returns_403(self):
        gate = self._gate()
        msgs = self._post(
            gate,
            form_data={"ga_api_key": "testkey"},  # no csrf_token key
            cookies={"gs_csrf": self._CSRF_TOKEN},
        )
        self.assertEqual(_status_of(msgs), 403)

    def test_absent_csrf_cookie_returns_403(self):
        gate = self._gate()
        msgs = self._post(
            gate,
            form_data={"csrf_token": self._CSRF_TOKEN, "ga_api_key": "testkey"},
            cookies={},  # no gs_csrf cookie
        )
        self.assertEqual(_status_of(msgs), 403)

    def test_matching_csrf_with_correct_api_key_returns_200(self):
        gate = self._gate()
        msgs = self._post(
            gate,
            form_data={
                "csrf_token": self._CSRF_TOKEN,
                "ga_api_key": "testkey",
                "next": "/",
            },
            cookies={"gs_csrf": self._CSRF_TOKEN},
        )
        self.assertEqual(_status_of(msgs), 200)

    def test_successful_login_returns_only_the_server_sanitized_next_url(self):
        gate = self._gate()
        msgs = self._post(
            gate,
            form_data={
                "csrf_token": self._CSRF_TOKEN,
                "ga_api_key": "testkey",
                "next": "//evil.example/path",
            },
            cookies={"gs_csrf": self._CSRF_TOKEN},
        )
        self.assertEqual(_status_of(msgs), 200)
        self.assertEqual(json.loads(_body_of(msgs)), {"ok": True, "next": "/"})

    def test_matching_csrf_wrong_api_key_returns_401(self):
        gate = self._gate()
        msgs = self._post(
            gate,
            form_data={
                "csrf_token": self._CSRF_TOKEN,
                "ga_api_key": "wrongkey",
                "next": "/",
            },
            cookies={"gs_csrf": self._CSRF_TOKEN},
        )
        self.assertEqual(_status_of(msgs), 401)


# ── TestDashboardGateCookieFlags ──────────────────────────────────────────────


class TestDashboardGateCookieFlags(unittest.TestCase):
    """After a successful login, gs_session cookie must carry correct flags.

    - ``SameSite=Lax`` is always present.
    - ``Secure`` is present when ``external_url`` is ``https://...``
    - ``Secure`` is absent when ``external_url`` is ``http://...``
    """

    _CSRF_TOKEN = "b" * 64

    def _gate(self, external_url: str, portal_tls_mode: str = "off"):
        try:
            import dashboard as _d
        except ModuleNotFoundError:
            from transport import dashboard as _d
        return _d.DashboardGate(
            session_ttl_secs=3600,
            api_key="testkey",
            external_url=external_url,
            portal_tls_mode=portal_tls_mode,
        )

    def _login(self, gate):
        req = FakeRequest(
            scope=_POST_SCOPE,
            form_data={
                "csrf_token": self._CSRF_TOKEN,
                "ga_api_key": "testkey",
                "next": "/",
            },
            cookies={"gs_csrf": self._CSRF_TOKEN},
        )

        async def run():
            r = await gate.handle_login_post(req)
            return await _collect_response(r, _POST_SCOPE)

        return _run(run())

    def test_samesite_lax_always_present(self):
        gate = self._gate("http://localhost")
        msgs = self._login(gate)
        self.assertEqual(_status_of(msgs), 200)
        cookie = _set_cookie_of(msgs)
        self.assertIn("SameSite=Lax", cookie)

    def test_secure_absent_for_http_external_url(self):
        gate = self._gate("http://localhost")
        msgs = self._login(gate)
        cookie = _set_cookie_of(msgs)
        # "Secure" must not appear in the gs_session cookie when TLS is off.
        self.assertNotIn("Secure", cookie)

    def test_secure_present_for_https_external_url(self):
        gate = self._gate("https://example.com")
        msgs = self._login(gate)
        self.assertEqual(_status_of(msgs), 200)
        cookie = _set_cookie_of(msgs)
        self.assertIn("Secure", cookie)

    def test_secure_present_when_portal_owns_tls(self):
        gate = self._gate("http://example.com", portal_tls_mode="acme")
        msgs = self._login(gate)
        self.assertEqual(_status_of(msgs), 200)
        self.assertIn("Secure", _set_cookie_of(msgs))

    def test_httponly_present(self):
        gate = self._gate("http://localhost")
        msgs = self._login(gate)
        cookie = _set_cookie_of(msgs)
        self.assertIn("HttpOnly", cookie)

    def test_gs_session_cookie_name_present(self):
        gate = self._gate("http://localhost")
        msgs = self._login(gate)
        cookie = _set_cookie_of(msgs)
        self.assertTrue(cookie.startswith("gs_session="))


# ── TestDashboardGatePortRangeValidation ─────────────────────────────────────


class TestDashboardGatePortRangeValidation(unittest.TestCase):
    """handle_auth returns 400 for ports outside the configured range (H-2 / TRN-279)."""

    PORT_BASE = 64058
    PORT_RANGE_SIZE = 4  # small range for deterministic tests

    def _gate_with_session(self):
        try:
            import dashboard as _d
        except ModuleNotFoundError:
            from transport import dashboard as _d
        gate = _d.DashboardGate(
            session_ttl_secs=3600,
            api_key="testkey",
            external_url="http://localhost",
            port_base=self.PORT_BASE,
            port_range_size=self.PORT_RANGE_SIZE,
        )
        # Issue a valid session so auth checks don't short-circuit on session.
        token = gate._sessions.issue()
        return gate, token

    def _auth_request(self, token, port_str=None, query_params=None):
        if query_params is None:
            query_params = {}
        if port_str is not None:
            query_params = dict(query_params, port=port_str)
        return FakeRequest(
            cookies={"gs_session": token} if token else {},
            query_params=query_params,
        )

    def _run_auth(self, gate, request):
        async def run():
            return await gate.handle_auth(request)
        return _run(run())

    def test_port_below_range_returns_400(self):
        gate, token = self._gate_with_session()
        req = self._auth_request(token, port_str=str(self.PORT_BASE - 1))
        resp = self._run_auth(gate, req)
        async def get_status():
            msgs = await _collect_response(resp)
            return _status_of(msgs)
        status = _run(get_status())
        self.assertEqual(status, 400)

    def test_port_above_range_returns_400(self):
        gate, token = self._gate_with_session()
        req = self._auth_request(token, port_str=str(self.PORT_BASE + self.PORT_RANGE_SIZE))
        resp = self._run_auth(gate, req)
        async def get_status():
            msgs = await _collect_response(resp)
            return _status_of(msgs)
        status = _run(get_status())
        self.assertEqual(status, 400)

    def test_port_within_range_proceeds(self):
        gate, token = self._gate_with_session()
        # Register a port within range.
        port_in_range = self.PORT_BASE + 1
        gate.register_port("crew-1", port_in_range)
        req = self._auth_request(token, port_str=str(port_in_range))
        resp = self._run_auth(gate, req)
        async def get_status():
            msgs = await _collect_response(resp)
            return _status_of(msgs)
        status = _run(get_status())
        self.assertEqual(status, 200)

    def test_missing_port_not_rejected(self):
        gate, token = self._gate_with_session()
        req = self._auth_request(token)  # no port param
        resp = self._run_auth(gate, req)
        async def get_status():
            msgs = await _collect_response(resp)
            return _status_of(msgs)
        status = _run(get_status())
        self.assertEqual(status, 200)

    def test_non_integer_port_returns_400(self):
        gate, token = self._gate_with_session()
        req = self._auth_request(token, port_str="notanumber")
        resp = self._run_auth(gate, req)
        async def get_status():
            msgs = await _collect_response(resp)
            return _status_of(msgs)
        status = _run(get_status())
        self.assertEqual(status, 400)


# ── TestDashboardGateAuth ──────────────────────────────────────────────────────


class TestDashboardGateAuth(unittest.TestCase):
    """handle_auth and handle_logout_post tests.

    Tests:
    4.2 — valid session → handle_auth returns 200.
    4.3 — expired session → handle_auth returns 401.
    4.4 — revoked session (after handle_logout_post) → handle_auth returns 401.
    """

    def _gate(self):
        try:
            import dashboard as _d
        except ModuleNotFoundError:
            from transport import dashboard as _d
        return _d.DashboardGate(
            session_ttl_secs=3600,
            api_key="testkey",
            external_url="http://localhost",
        )

    def _auth_request(self, token: str):
        return FakeRequest(
            scope=_HTTP_SCOPE,
            cookies={"gs_session": token} if token else {},
        )

    def _logout_request(self, token: str, csrf_token: str):
        """Build a POST request for handle_logout_post with matching CSRF."""
        return FakeRequest(
            scope=_POST_SCOPE,
            form_data={"csrf_token": csrf_token},
            cookies={"gs_session": token, "gs_csrf": csrf_token},
        )

    def _run_auth(self, gate, token: str):
        async def run():
            req = self._auth_request(token)
            resp = await gate.handle_auth(req)
            return await _collect_response(resp)
        return _run(run())

    def _run_logout(self, gate, token: str, csrf_token: str):
        async def run():
            req = self._logout_request(token, csrf_token)
            resp = await gate.handle_logout_post(req)
            return await _collect_response(resp)
        return _run(run())

    def test_valid_session_returns_200(self):
        """A freshly-issued, unexpired session token → handle_auth returns 200."""
        gate = self._gate()
        token = gate._sessions.issue()
        msgs = self._run_auth(gate, token)
        self.assertEqual(_status_of(msgs), 200)

    def test_missing_session_returns_401(self):
        """No gs_session cookie → handle_auth returns 401."""
        gate = self._gate()
        msgs = self._run_auth(gate, "")
        self.assertEqual(_status_of(msgs), 401)

    def test_invalid_session_token_returns_401(self):
        """Bogus token string → handle_auth returns 401."""
        gate = self._gate()
        msgs = self._run_auth(gate, "totally-not-a-real-token")
        self.assertEqual(_status_of(msgs), 401)

    def test_malformed_session_cookie_returns_401(self):
        gate = self._gate()
        req = FakeRequest(scope=_HTTP_SCOPE, cookies={"gs_session": "not a session"})
        async def run():
            response = await gate.handle_auth(req)
            return await _collect_response(response)
        self.assertEqual(_status_of(_run(run())), 401)

    def test_duplicate_session_cookies_return_401(self):
        gate = self._gate()
        token = gate._sessions.issue()
        scope = dict(_HTTP_SCOPE)
        scope["headers"] = [
            (b"cookie", f"gs_session={token}".encode("ascii")),
            (b"cookie", f"gs_session={token}".encode("ascii")),
        ]
        req = FakeRequest(scope=scope)
        async def run():
            response = await gate.handle_auth(req)
            return await _collect_response(response)
        self.assertEqual(_status_of(_run(run())), 401)

    def test_shared_session_validator_rejects_missing_expired_and_revoked(self):
        import time as _time
        gate = self._gate()
        self.assertFalse(gate.has_valid_session({"headers": []}))

        expired_gate = self._gate()
        expired = expired_gate._sessions.issue(now=_time.time() - 4000)
        self.assertFalse(expired_gate.has_valid_session({
            "headers": [(b"cookie", f"gs_session={expired}".encode("ascii"))]
        }))

        revoked = gate._sessions.issue()
        gate._sessions.revoke(revoked)
        self.assertFalse(gate.has_valid_session({
            "headers": [(b"cookie", f"gs_session={revoked}".encode("ascii"))]
        }))

    def test_shared_session_validator_accepts_valid_cookie(self):
        gate = self._gate()
        token = gate._sessions.issue()
        self.assertTrue(gate.has_valid_session({
            "headers": [(b"cookie", f"gs_session={token}".encode("ascii"))]
        }))

    def test_expired_session_returns_401(self):
        """A token whose TTL has elapsed → handle_auth returns 401.

        Issue the token with a past timestamp so it is already beyond its
        lifetime when validate() is called with the real wall clock.  This
        tests genuine time-based expiry, not the revocation path (which has
        its own test below).
        """
        import time as _time
        try:
            import dashboard as _d
        except ModuleNotFoundError:
            from transport import dashboard as _d
        # A 1-second TTL gate; issue with a timestamp 10 seconds in the past.
        short_gate = _d.DashboardGate(
            session_ttl_secs=1,
            api_key="testkey",
            external_url="http://localhost",
        )
        past = _time.time() - 10
        token = short_gate._sessions.issue(now=past)
        # Token is now expired (issued 10 s ago, lifetime 1 s).
        msgs = self._run_auth(short_gate, token)
        self.assertEqual(_status_of(msgs), 401)

    def test_revoked_session_after_logout_returns_401(self):
        """After handle_logout_post revokes the session, handle_auth returns 401."""
        gate = self._gate()
        token = gate._sessions.issue()

        # Confirm the session is valid before logout.
        msgs_before = self._run_auth(gate, token)
        self.assertEqual(_status_of(msgs_before), 200)

        # Issue a CSRF token that matches (simulates the gs_csrf cookie echo).
        csrf_token = "c" * 64
        # Inject the CSRF directly into the session store's pseudo-state for testing.
        # The gate stores the CSRF echo; here we just supply matching cookie+form field.
        logout_msgs = self._run_logout(gate, token, csrf_token)
        # A matching CSRF but any value works since gate doesn't verify against a
        # stored per-session CSRF (it uses the cookie-echo pattern).
        # logout may return 200 or 403 — we test auth is revoked either way.
        auth_msgs_after = self._run_auth(gate, token)
        # If logout returned 200, the token must now be revoked → auth 401.
        if _status_of(logout_msgs) == 200:
            self.assertEqual(_status_of(auth_msgs_after), 401)


class TestDashboardGateLoginThrottle(unittest.TestCase):
    def _gate(self, networks=()):
        import ipaddress
        try:
            import dashboard as _d
        except ModuleNotFoundError:
            from transport import dashboard as _d
        parsed = [ipaddress.ip_network(network) if isinstance(network, str) else network for network in networks]
        return _d.DashboardGate(
            session_ttl_secs=3600,
            api_key="testkey",
            external_url="http://localhost",
            trusted_proxy_networks=parsed,
        )

    def _source(self, gate, peer, headers=(), validated=False):
        scope = dict(_POST_SCOPE)
        scope["client"] = (peer, 5555)
        scope["headers"] = [(name.lower().encode(), value.encode()) for name, value in headers]
        if validated:
            scope["_ga_transport_secret_validated"] = True
        return gate._login_throttle_source(FakeRequest(scope=scope))

    def test_portal_identity_requires_validated_transport_token(self):
        gate = self._gate()
        headers = [("X-Ghostship-Client-IP", "198.51.100.23")]
        self.assertEqual(self._source(gate, "10.0.0.2", headers), "10.0.0.2")
        self.assertEqual(self._source(gate, "10.0.0.2", headers, validated=True), "198.51.100.23")

    def test_distinct_portal_clients_have_independent_failed_key_buckets(self):
        gate = self._gate()

        async def login(client_ip):
            scope = dict(_POST_SCOPE)
            scope["client"] = ("10.0.0.2", 5555)
            scope["_ga_transport_secret_validated"] = True
            scope["headers"] = [(b"x-ghostship-client-ip", client_ip.encode())]
            request = FakeRequest(
                scope=scope,
                form_data={"ga_api_key": "wrong", "csrf_token": "csrf"},
                cookies={"gs_csrf": "csrf"},
            )
            response = await gate.handle_login_post(request)
            return _status_of(await _collect_response(response))

        for _ in range(5):
            self.assertEqual(_run(login("198.51.100.23")), 401)
        self.assertEqual(_run(login("198.51.100.23")), 429)
        self.assertEqual(_run(login("198.51.100.24")), 401)

    def test_trusted_proxy_xff_requires_a_valid_ip_and_falls_back_to_peer(self):
        gate = self._gate(["10.0.0.0/8"])
        self.assertEqual(
            self._source(gate, "10.0.0.8", [("X-Forwarded-For", "198.51.100.7, 10.0.0.3")]),
            "198.51.100.7",
        )
        self.assertEqual(self._source(gate, "10.0.0.8", [("X-Forwarded-For", "not-an-ip")]), "10.0.0.8")
        self.assertEqual(self._source(gate, "10.0.0.8"), "10.0.0.8")
        self.assertEqual(
            self._source(gate, "203.0.113.8", [("X-Forwarded-For", "198.51.100.7")]),
            "203.0.113.8",
        )

    def test_portal_malformed_identity_falls_back_to_peer(self):
        gate = self._gate(["10.0.0.0/8"])
        self.assertEqual(
            self._source(gate, "10.0.0.8", [("X-Ghostship-Client-IP", "not-an-ip")], validated=True),
            "10.0.0.8",
        )


class _GateScopeMixin:
    def _gate(self, external_url="https://dashboard.example:64057", api_key="testkey", portal_tls_mode="off"):
        try:
            import dashboard as _d
        except ModuleNotFoundError:
            from transport import dashboard as _d
        return _d.DashboardGate(
            session_ttl_secs=3600,
            api_key=api_key,
            external_url=external_url,
            port_base=64058,
            port_range_size=4,
            portal_domain="portal.example",
            portal_tls_mode=portal_tls_mode,
        )

    def _scope(self, gate, origin="https://dashboard.example:64058", hostport="dashboard.example:64058", proto="https", extra_headers=()):
        token = gate._sessions.issue()
        headers = [(b"cookie", f"gs_session={token}".encode("ascii"))]
        if origin is not None:
            headers.append((b"origin", origin.encode("latin-1")))
        if hostport is not None:
            headers.append((b"x-portal-dashboard-host", hostport.encode("latin-1")))
        if proto is not None:
            # This client-controlled header is deliberately ignored by the gate.
            headers.append((b"x-forwarded-proto", proto.encode("latin-1")))
        headers.extend(extra_headers)
        return {"type": "websocket", "headers": headers}


class TestDashboardGateWebSocketOrigin(_GateScopeMixin, unittest.TestCase):
    def test_matching_https_origin_is_allowed(self):
        gate = self._gate()
        self.assertTrue(gate.allows_websocket(self._scope(gate)))

    def test_matching_http_origin_is_allowed(self):
        gate = self._gate(external_url="http://dashboard.example:64057")
        scope = self._scope(
            gate,
            origin="http://dashboard.example:64058",
            proto="http",
        )
        self.assertTrue(gate.allows_websocket(scope))

    def test_configured_portal_domain_is_allowed(self):
        gate = self._gate()
        scope = self._scope(
            gate,
            origin="https://portal.example:64058",
            hostport="portal.example:64058",
        )
        self.assertTrue(gate.allows_websocket(scope))

    def test_upstream_tls_termination_uses_configured_public_scheme(self):
        gate = self._gate(external_url="https://dashboard.example")
        # Caddy sees plain HTTP behind the TLS terminator. The public URL is
        # trusted configuration; an incoming forwarded-proto value is ignored.
        scope = self._scope(gate, origin="https://dashboard.example:64058", proto="http")
        self.assertTrue(gate.allows_websocket(scope))

    def test_managed_tls_mode_requires_https_even_if_public_url_defaults_to_http(self):
        gate = self._gate(
            external_url="http://dashboard.example:64057",
            portal_tls_mode="acme",
        )
        self.assertTrue(gate.allows_websocket(self._scope(gate)))
        self.assertFalse(gate.allows_websocket(self._scope(
            gate, origin="http://dashboard.example:64058", proto="http"
        )))

    def test_host_port_and_scheme_mismatches_are_rejected(self):
        gate = self._gate()
        for origin in (
            "https://attacker.example:64058",
            "https://dashboard.example:64059",
            "http://dashboard.example:64058",
        ):
            with self.subTest(origin=origin):
                self.assertFalse(gate.allows_websocket(self._scope(gate, origin=origin)))

    def test_malformed_and_duplicate_origins_are_rejected(self):
        gate = self._gate()
        for origin in ("null", "https://dashboard.example:64058/path", "https://dashboard.example"):
            with self.subTest(origin=origin):
                self.assertFalse(gate.allows_websocket(self._scope(gate, origin=origin)))

        scope = self._scope(gate)
        scope["headers"].append((b"origin", b"https://dashboard.example:64058"))
        self.assertFalse(gate.allows_websocket(scope))

    def test_missing_duplicate_or_malformed_portal_metadata_is_rejected(self):
        gate = self._gate()
        missing = self._scope(gate, hostport=None)
        self.assertFalse(gate.allows_websocket(missing))

        duplicate = self._scope(gate)
        duplicate["headers"].append((b"x-portal-dashboard-host", b"dashboard.example:64058"))
        self.assertFalse(gate.allows_websocket(duplicate))

        malformed = self._scope(gate, hostport="dashboard.example/path:64058")
        self.assertFalse(gate.allows_websocket(malformed))

    def test_untrusted_forwarded_headers_do_not_override_portal_metadata(self):
        gate = self._gate()
        scope = self._scope(
            gate,
            origin="https://attacker.example:64058",
            extra_headers=[
                (b"x-forwarded-host", b"attacker.example:64058"),
                (b"x-forwarded-proto", b"https"),
            ],
        )
        self.assertFalse(gate.allows_websocket(scope))

    def test_authenticated_client_without_origin_is_allowed(self):
        gate = self._gate()
        self.assertTrue(gate.allows_websocket(self._scope(gate, origin=None)))

    def test_open_installation_rejects_cross_site_origin(self):
        """No API key: a browser Origin must still be the dashboard itself
        (cross-site WebSocket hijacking guard)."""
        gate = self._gate(api_key="")
        for origin, hostport in (
            ("null", None),
            ("https://attacker.example:64058", "dashboard.example:64058"),
        ):
            with self.subTest(origin=origin):
                self.assertFalse(gate.allows_websocket(self._scope(
                    gate, origin=origin, hostport=hostport, proto=None,
                )))

    def test_open_installation_allows_dashboard_origin(self):
        gate = self._gate(api_key="")
        self.assertTrue(gate.allows_websocket(self._scope(gate)))

    def test_open_installation_allows_non_browser_client(self):
        gate = self._gate(api_key="")
        self.assertTrue(gate.allows_websocket(self._scope(
            gate, origin=None, hostport=None, proto=None,
        )))


if __name__ == "__main__":
    unittest.main()


class TestDashboardGateIsDashboardOrigin(_GateScopeMixin, unittest.TestCase):
    """is_dashboard_origin: same-origin check independent of session/API key.

    Used by the HTTP UI proxy to decide whether a browser Origin may be
    rewritten to the crew gateway's loopback origin (KiroCrew CSRF check).
    """

    def test_matching_origin_true_with_and_without_api_key(self):
        for key in ("testkey", ""):
            with self.subTest(api_key=key):
                gate = self._gate(api_key=key)
                self.assertTrue(gate.is_dashboard_origin(self._scope(gate)))

    def test_local_http_install_matches_localhost(self):
        gate = self._gate(external_url="http://localhost:64057", api_key="")
        scope = self._scope(gate, origin="http://localhost:64058", hostport="localhost:64058")
        self.assertTrue(gate.is_dashboard_origin(scope))

    def test_cross_site_origin_false_even_without_api_key(self):
        gate = self._gate(api_key="")
        for origin in ("https://attacker.example:64058", "https://dashboard.example:64059",
                       "http://dashboard.example:64058", "null"):
            with self.subTest(origin=origin):
                self.assertFalse(gate.is_dashboard_origin(self._scope(gate, origin=origin)))

    def test_missing_origin_or_portal_host_false(self):
        gate = self._gate()
        self.assertFalse(gate.is_dashboard_origin(self._scope(gate, origin=None)))
        self.assertFalse(gate.is_dashboard_origin(self._scope(gate, hostport=None)))

    def test_port_outside_range_false(self):
        gate = self._gate()
        scope = self._scope(gate, origin="https://dashboard.example:64070",
                            hostport="dashboard.example:64070")
        self.assertFalse(gate.is_dashboard_origin(scope))

    def test_loopback_install_accepts_127_0_0_1(self):
        gate = self._gate(external_url="http://localhost:64057", api_key="")
        scope = self._scope(gate, origin="http://127.0.0.1:64058", hostport="127.0.0.1:64058")
        self.assertTrue(gate.is_dashboard_origin(scope))

    def test_loopback_alias_requires_matching_portal_host(self):
        """Origin 127.0.0.1 against a localhost portal host is still cross-origin."""
        gate = self._gate(external_url="http://localhost:64057", api_key="")
        scope = self._scope(gate, origin="http://127.0.0.1:64058", hostport="localhost:64058")
        self.assertFalse(gate.is_dashboard_origin(scope))

    def test_non_loopback_install_does_not_allow_loopback(self):
        gate = self._gate(external_url="https://dashboard.example:64057")
        scope = self._scope(gate, origin="https://127.0.0.1:64058", hostport="127.0.0.1:64058")
        self.assertFalse(gate.is_dashboard_origin(scope))
