"""transport/dashboard.py — dashboard auth/session gate.

``DashboardGate`` encapsulates the dashboard state cluster that previously
lived as five module-level globals in ``server.py``
(``_dashboard_throttle``, ``_gs_sessions``, ``_dashboard_csrf_token``,
``_dashboard_port_crew``, ``_dashboard_port_crew_lock``) together with the four
HTTP handlers that operate on it. Collecting them into one stateful object
makes the previously-implicit dependencies (session TTL, API key, TLS mode)
explicit constructor arguments.

This module imports ``security`` (for ``Throttle`` and ``SessionStore``). It
deliberately lives here rather than in ``caddy.py`` — ``caddy.py``'s documented
acyclic import constraint is stdlib/httpx/config/registry only, never
``security`` — so ``caddy.py`` stays limited to port allocation and the Caddy
admin API.

Dual-path import pattern (container flat layout vs. local dev package):
    try:
        import dashboard as _dashboard        # /app/dashboard.py (container)
    except ModuleNotFoundError:
        from transport import dashboard as _dashboard   # local dev
"""

from __future__ import annotations

import hmac
import ipaddress
import logging
import re
import secrets
import threading
import unicodedata
from urllib.parse import urlsplit

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

try:
    import security as _security          # container: flat in /app
except ModuleNotFoundError:
    from transport import security as _security  # local dev


# Keep the original logger name — operators grep "transport.server" and tests
# assert on it (same rationale as auth.py).
logger = logging.getLogger("transport.server")


def _scope_header_values(scope: dict, header_name: str) -> list[str]:
    """Return every raw ASGI value for one header without collapsing duplicates."""
    expected = header_name.lower().encode("ascii")
    values = []
    for name, value in scope.get("headers", []):
        if name.lower() == expected:
            values.append(value.decode("latin-1") if isinstance(value, bytes) else str(value))
    return values


_LOOPBACK_DASHBOARD_HOSTS = frozenset({"localhost", "127.0.0.1"})


def _normalise_hostname(hostname: str) -> str | None:
    if not hostname or any(ch.isspace() or ord(ch) < 0x21 or ord(ch) == 0x7f for ch in hostname):
        return None
    try:
        return hostname.encode("idna").decode("ascii").lower().rstrip(".")
    except UnicodeError:
        return None


def _parse_origin(value: str) -> tuple[str, str, int] | None:
    """Parse a serialized browser origin, requiring an explicit dashboard port."""
    if not value or value != value.strip():
        return None
    try:
        parsed = urlsplit(value)
        scheme = parsed.scheme.lower()
        hostname = parsed.hostname
        port = parsed.port
        if (
            scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path
            or parsed.query
            or parsed.fragment
            or hostname is None
            or port is None
        ):
            return None
    except ValueError:
        return None
    normalised = _normalise_hostname(hostname)
    if normalised is None:
        return None
    return scheme, normalised, port


def _parse_hostport(value: str) -> tuple[str, int] | None:
    """Parse Caddy's trusted request hostport metadata."""
    if not value or value != value.strip():
        return None
    try:
        parsed = urlsplit(f"//{value}")
        hostname = parsed.hostname
        port = parsed.port
        if (
            parsed.netloc != value
            or parsed.path
            or parsed.query
            or parsed.fragment
            or parsed.username is not None
            or parsed.password is not None
            or hostname is None
            or port is None
        ):
            return None
    except ValueError:
        return None
    normalised = _normalise_hostname(hostname)
    if normalised is None:
        return None
    return normalised, port


# SEC-09 — open redirect guard for /dashboard/login ?next=
def _validate_next_url(url: str) -> str:
    """Validate next_url is a safe same-origin relative path.

    Returns a sanitised path, falling back to "/" for any value that could
    enable an open redirect (protocol-relative URLs, javascript: URIs, or
    anything that is not a relative path).
    """
    if not url:
        return "/"
    # NFKC normalise before any check: collapses Unicode lookalike sequences
    # that could bypass path prefix or scheme guards (L-1 / SEC-09).
    url = unicodedata.normalize("NFKC", url)
    # Must be a relative path starting with / but not // (protocol-relative).
    # The leading-slash guard already blocks javascript: and //evil.com inputs.
    if not url.startswith("/") or url.startswith("//"):
        return "/"
    # Browsers treat "\\" as "/" in a path, so "/\\evil.com" becomes "//evil.com".
    # Reject backslashes and control characters outright.
    if "\\" in url or any(ord(ch) < 0x20 for ch in url):
        return "/"
    return url


class DashboardGate:
    """Encapsulates dashboard auth/session state and its HTTP handlers.

    Owns:
      - ``_throttle``    — brute-force protection for /dashboard/login.
      - ``_sessions``    — bounded, revocable gs_session store.
      - ``_port_crew``   — dashboard-port → crew_id map for forward_auth lookups.
      - ``_port_crew_lock`` — guards read-modify-write of ``_port_crew``.

    Constructor dependencies (previously implicit module globals):
      - ``session_ttl_secs`` — gs_session lifetime (``cfg.ga_portal_session_ttl_secs``).
      - ``api_key``          — ``GA_API_KEY``; empty means open-access dashboard.
      - ``external_url``     — transport's public base URL (``cfg.public_base_url()``).
      - ``portal_tls_mode``  — Caddy TLS mode; selects HTTPS when Caddy owns TLS.
    """

    # Cookie name for the CSRF token (SameSite=Strict, HttpOnly=False so JS
    # can read it and echo it in the form body — cookie-echo pattern, H-1).
    _CSRF_COOKIE = "gs_csrf"

    def __init__(
        self,
        session_ttl_secs: float,
        api_key: str,
        external_url: str,
        *,
        port_base: int = 64058,
        port_range_size: int = 64,
        portal_domain: str = "",
        portal_tls_mode: str = "off",
        trusted_proxy_networks: list | None = None,
    ) -> None:
        # Dashboard login is guarded by security.Throttle (brute-force
        # protection) and gs_session cookies are backed by
        # security.SessionStore (bounded, revocable). Both carry their own
        # internal lock and hold state in memory — lost on transport restart
        # (acceptable — users re-login; an active attacker only regains the
        # throttle window).
        self._throttle = _security.Throttle(max_failures=5, window_secs=900)
        self._sessions = _security.SessionStore(lifetime_secs=session_ttl_secs)
        self._api_key = api_key
        self._trusted_proxy_networks = tuple(trusted_proxy_networks or ())
        self._allowed_dashboard_hosts: set[str] = set()
        for candidate in (external_url, portal_domain):
            if not candidate:
                continue
            try:
                parsed = urlsplit(candidate if "://" in candidate else f"//{candidate}")
                hostname = parsed.hostname
            except ValueError:
                hostname = None
            normalised = _normalise_hostname(hostname or "")
            if normalised:
                self._allowed_dashboard_hosts.add(normalised)
                if normalised in _LOOPBACK_DASHBOARD_HOSTS:
                    # A loopback dashboard is reachable as either name; Caddy
                    # only publishes on 127.0.0.1, so both are the same origin
                    # in practice and neither is DNS-rebindable.
                    self._allowed_dashboard_hosts.update(_LOOPBACK_DASHBOARD_HOSTS)
        try:
            configured_scheme = urlsplit(external_url).scheme.lower()
        except ValueError:
            configured_scheme = ""
        self._dashboard_scheme = (
            "https"
            if portal_tls_mode in {"internal", "tailscale", "acme"}
            else configured_scheme if configured_scheme in {"http", "https"}
            else "http"
        )
        # Session cookies follow the externally visible dashboard scheme. When
        # Caddy owns TLS, its mode is authoritative; with TLS off, external_url
        # carries the configured scheme for an upstream TLS terminator.
        self._secure = self._dashboard_scheme == "https"
        # Port range for forward_auth validation (H-2 / TRN-279).
        self._port_base = port_base
        self._port_range_size = port_range_size
        # Portal (ga-portal) is the sole dashboard proxy. Port→crew mapping is
        # retained for forward_auth lookups by handle_auth.
        self._port_crew: dict[int, str] = {}  # port → crew_id
        # Guards all read-modify-write access to _port_crew, a mix of asyncio
        # and startup contexts.
        self._port_crew_lock = threading.Lock()

    def _login_throttle_source(self, request: Request) -> str | None:
        """Resolve the validated client identity for failed-key throttling."""
        scope = request.scope
        client = getattr(request, "client", None)
        peer = getattr(client, "host", None) if client is not None else None
        if peer is None:
            scope_client = scope.get("client")
            peer = scope_client[0] if isinstance(scope_client, (tuple, list)) and scope_client else None

        portal_values = _scope_header_values(scope, "x-ghostship-client-ip")
        if scope.get("_ga_transport_secret_validated") and portal_values:
            if len(portal_values) != 1:
                return peer
            try:
                return str(ipaddress.ip_address(portal_values[0].strip()))
            except ValueError:
                return peer

        if peer is None:
            return None
        try:
            peer_address = ipaddress.ip_address(peer)
        except ValueError:
            return peer
        if not any(peer_address in network for network in self._trusted_proxy_networks):
            return peer

        forwarded_values = _scope_header_values(scope, "x-forwarded-for")
        if len(forwarded_values) != 1:
            return peer
        forwarded = forwarded_values[0].split(",", 1)[0].strip()
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError:
            return peer

    # ── Port registry ─────────────────────────────────────────────────────────

    def register_port(self, crew_id: str, port: int) -> None:
        """Record the dashboard-port → crew_id mapping for forward_auth lookups."""
        with self._port_crew_lock:
            self._port_crew[int(port)] = crew_id

    def release_port(self, port: int) -> None:
        """Remove a dashboard-port mapping (no-op if absent)."""
        with self._port_crew_lock:
            self._port_crew.pop(int(port), None)

    def has_valid_session(self, scope: dict) -> bool:
        """Validate the original request's dashboard session from raw headers.

        Reading raw ASGI headers lets HTTP and WebSocket handshakes share the
        same revocable session store and reject duplicate session cookies rather
        than relying on a parser that may silently choose one value.
        """
        if not self._api_key:
            return True

        session_tokens: list[str] = []
        for cookie_header in _scope_header_values(scope, "cookie"):
            for item in cookie_header.split(";"):
                name, separator, value = item.strip().partition("=")
                if name.strip() != "gs_session":
                    continue
                if not separator or value != value.strip():
                    return False
                session_tokens.append(value)

        if len(session_tokens) != 1:
            return False
        token = session_tokens[0]
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
            return False
        return self._sessions.validate(token)

    def allows_websocket(self, scope: dict) -> bool:
        """Authorize a dashboard WebSocket session and optional browser Origin."""
        if not self.has_valid_session(scope):
            return False

        origins = _scope_header_values(scope, "origin")
        if not origins:
            # Non-browser clients do not send Origin.
            return True
        # Browsers always send Origin on WebSocket handshakes and apply no
        # CORS to them, so the Origin must be the dashboard itself even when
        # no API key is set — otherwise any web page could open the crew's
        # WS (the proxy rewrites Origin for KiroCrew, bypassing its own check).
        return self.is_dashboard_origin(scope)

    def is_dashboard_origin(self, scope: dict) -> bool:
        """True when the request's single browser Origin is the dashboard itself.

        Compares Origin against the portal-supplied ``X-Portal-Dashboard-Host``
        (set by Caddy, trusted only alongside the portal secret), the allowed
        dashboard hosts, the dashboard port range and the external scheme.
        Independent of session or API-key state.
        """
        origins = _scope_header_values(scope, "origin")
        if len(origins) != 1:
            return False
        origin = _parse_origin(origins[0])
        if origin is None:
            return False

        portal_hosts = _scope_header_values(scope, "x-portal-dashboard-host")
        if len(portal_hosts) != 1:
            return False
        portal_hostport = _parse_hostport(portal_hosts[0])
        if portal_hostport is None:
            return False

        host, port = portal_hostport
        if host not in self._allowed_dashboard_hosts:
            return False
        if not self._port_base <= port < self._port_base + self._port_range_size:
            return False
        return origin == (self._dashboard_scheme, host, port)

    # ── Dashboard auth HTTP handlers ──────────────────────────────────────────

    async def handle_login_post(self, request: Request) -> Response:
        """POST /dashboard/login — validate ga_api_key, issue gs_session cookie.

        Reads ``ga_api_key`` from the form body, constant-time compares against
        the configured API key. On success returns 200 + ``Set-Cookie:
        gs_session=...``. On failure returns 401 with no cookie.
        """
        if not self._api_key:
            # No API key configured — dashboard login is only meaningful with one.
            return Response(status_code=401)

        # Portal identity is trusted only after the outer transport-secret gate
        # validates its token. Other trusted proxies may provide a validated XFF
        # client address; every other request falls back to its socket peer.
        throttle_source = self._login_throttle_source(request)
        # Throttle brute-force attempts before touching the credential (avoids a
        # timing oracle on the reject path — see design D3).
        if self._throttle.is_locked(account="dashboard", source=throttle_source):
            return Response(status_code=429)

        try:
            form = await request.form()
            provided = str(form.get("ga_api_key", ""))
            # Read and validate CSRF token before touching the API-key path.
            # Cookie-echo pattern (H-1 / TRN-272): the form echoes the value of
            # the gs_csrf cookie; compare the echoed form field against the
            # cookie to verify same-origin submission.
            # Fail-fast on forged submissions (design.md D4).
            provided_csrf = str(form.get("csrf_token", ""))
            cookie_csrf = request.cookies.get(self._CSRF_COOKIE, "")
            # Capture the submitted next URL so the server — not the client —
            # is the source of truth for the post-login redirect target.
            next_url = _validate_next_url(str(form.get("next", "/")))
        except Exception:
            return Response(status_code=400)

        # Both fields must be non-empty and identical; constant-time compare
        # prevents timing oracles on the CSRF check.
        if not cookie_csrf or not hmac.compare_digest(provided_csrf, cookie_csrf):
            return Response(status_code=403)

        if not hmac.compare_digest(provided, self._api_key):
            self._throttle.record_failure(account="dashboard", source=throttle_source)
            return Response(status_code=401)

        self._throttle.record_success(account="dashboard", source=throttle_source)

        token = self._sessions.issue()
        # Build Set-Cookie header manually — avoids starlette version
        # differences and is more explicit about the exact cookie attributes.
        # The Secure flag follows the externally visible dashboard scheme (L-2).
        secure_attr = "; Secure" if self._secure else ""
        cookie_value = (
            f"gs_session={token}; HttpOnly; SameSite=Lax{secure_attr}; Path=/"
        )
        # Return the server-sanitised next URL in the JSON body so the
        # login-form JS redirects from _validate_next_url() output rather than
        # from the raw submitted FormData field (open-redirect fix).
        return JSONResponse(
            {"ok": True, "next": next_url},
            status_code=200,
            headers={"Set-Cookie": cookie_value},
        )

    async def handle_auth(self, request: Request) -> Response:
        """GET /dashboard/auth — Caddy forward_auth endpoint.

        Validates the ``gs_session`` cookie. On 200 returns
        ``X-Crew-Cookie: mc_token_5476=<crew_cookie>`` so Caddy's
        ``copy_headers`` injects it into the upstream request to the crew
        gateway. The target crew is identified from the incoming dashboard port
        via ``_port_crew``. Returns 401 on missing/invalid session.

        When the API key is not configured, the dashboard is open-access and
        all requests are passed through immediately (200) without a session
        check.
        """
        # Open-access mode: no API key means no session gate.
        if not self._api_key:
            return Response(status_code=200)

        if not self.has_valid_session(request.scope):
            return Response(status_code=401)

        # Determine which crew this request is for by looking up the incoming
        # port. In Caddy mode the forward_auth call comes from ga-portal →
        # ga-transport, so we read the X-Forwarded-For / X-Real-Port Caddy
        # passes, or fall back to reading the original dashboard-port from a
        # custom header that the Caddy server config can inject.
        # The simplest Caddy-compatible approach: encode the crew's port in the
        # forward_auth URI, e.g. /dashboard/auth?port=64058. Caddy's
        # forward_auth directive supports arbitrary URIs. We derive the crew
        # from the port.
        port_str = request.query_params.get("port", "")
        crew_id: str | None = None
        if port_str:
            try:
                port_int = int(port_str)
                # H-2 / TRN-279: reject ports outside the configured dashboard range.
                if not (self._port_base <= port_int < self._port_base + self._port_range_size):
                    return Response(status_code=400)
                with self._port_crew_lock:
                    crew_id = self._port_crew.get(port_int)
            except ValueError:
                return Response(status_code=400)

        if crew_id is None:
            # Fallback: check X-Forwarded-Port or X-Dashboard-Port header
            fwd_port = request.headers.get("x-dashboard-port", "")
            if fwd_port:
                try:
                    with self._port_crew_lock:
                        crew_id = self._port_crew.get(int(fwd_port))
                except ValueError:
                    pass

        if crew_id is None:
            # Last resort: return 200 (session is valid; crew cookie is injected
            # directly by Caddy's crew proxy config, not here).
            return Response(status_code=200)

        # Valid session — return 200 to allow Caddy to proxy to the crew
        # gateway. The mc_token_5476 cookie is injected by the Caddy crew proxy
        # config.
        return Response(status_code=200)

    async def handle_logout_post(self, request: Request) -> Response:
        """POST /dashboard/logout — revoke the gs_session and clear the cookie.

        Validates the current ``gs_session`` cookie; returns 401 when it is
        missing/invalid. On a valid token, revokes it in the session store and
        responds with a ``Set-Cookie`` header that clears the cookie in the
        browser.
        """
        # Logout is a state-changing POST — validate the CSRF token before any
        # session check, matching the login POST pattern. Cookie-echo: compare
        # the echoed form field against the gs_csrf cookie (H-1 / TRN-272).
        # Reject a missing or mismatched token with 403.
        try:
            form = await request.form()
            provided_csrf = str(form.get("csrf_token", ""))
        except Exception:
            return Response(status_code=400)

        cookie_csrf = request.cookies.get(self._CSRF_COOKIE, "")
        if not cookie_csrf or not hmac.compare_digest(provided_csrf, cookie_csrf):
            return Response(status_code=403)

        token = request.cookies.get("gs_session", "")
        if not self._sessions.validate(token):
            return Response(status_code=401)

        self._sessions.revoke(token)
        return Response(
            status_code=200,
            content="OK",
            headers={
                "Set-Cookie": (
                    "gs_session=; Max-Age=0; "
                    "Expires=Thu, 01 Jan 1970 00:00:00 GMT; "
                    "HttpOnly; SameSite=Lax; Path=/"
                )
            },
        )

    async def handle_login_get(self, request: Request) -> Response:
        """GET /dashboard/login — serve the minimal HTML login form.

        Accepts an optional ``?next=<url>`` query parameter for post-login
        redirect. Issues a fresh per-request CSRF nonce as the ``gs_csrf``
        cookie (SameSite=Strict, HttpOnly=False) so the form JS can read and
        echo it in the POST body (cookie-echo pattern, H-1 / TRN-272).
        """
        next_url = _validate_next_url(request.query_params.get("next", "/"))
        next_url_escaped = _security.encode_html_attr(next_url)
        # Read the per-request CSP nonce from the ASGI scope (D2). When
        # SecurityHeadersMiddleware ran, it stored a fresh CSPRNG token at
        # scope["csp_nonce"]. In contexts without the middleware (unit tests,
        # GA_ENABLE_SECURITY_HEADERS off) the key is absent and nonce_attr
        # is empty — the page still works; browsers simply have no nonce to match.
        nonce = request.scope.get("csp_nonce") if hasattr(request, "scope") else None
        nonce_attr = f' nonce="{nonce}"' if nonce else ""
        # Generate a per-request CSRF nonce (H-1). The nonce is set as the
        # gs_csrf cookie (SameSite=Strict, HttpOnly=False) so the login-form JS
        # can read it with document.cookie and echo it in the POST body. The POST
        # handler compares the echoed form field against the cookie value.
        csrf_nonce = secrets.token_hex(32)
        secure_attr = "; Secure" if self._secure else ""
        csrf_cookie = (
            f"{self._CSRF_COOKIE}={csrf_nonce}; SameSite=Strict{secure_attr}; Path=/"
        )
        # Simple HTML login page — no external dependencies. All CSS/JS inline.
        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ghostship — Login</title>
<style{nonce_attr}>
  body {{ font-family: sans-serif; display: flex; align-items: center;
         justify-content: center; min-height: 100vh; margin: 0;
         background: #0f0f0f; color: #e8e8e8; }}
  .card {{ background: #1a1a1a; border: 1px solid #333; border-radius: 8px;
           padding: 2rem; width: 360px; box-sizing: border-box; }}
  .hero {{ text-align: center; font-size: 3.5rem; line-height: 1;
           margin: 0 0 0.5rem; animation: float 3s ease-in-out infinite; }}
  h1 {{ font-size: 1.2rem; margin: 0 0 1.75rem; text-align: center; }}
  label {{ display: block; font-size: 0.85rem; color: #aaa; margin-bottom: 0.5rem; }}
  .field {{ margin-bottom: 1.1rem; }}
  input {{ width: 100%; box-sizing: border-box; padding: 0.65rem 0.7rem;
           background: #0f0f0f; border: 1px solid #444; border-radius: 4px;
           color: #e8e8e8; font-size: 1rem; }}
  input:focus {{ outline: none; border-color: #7c3aed; }}
  .pw-wrap {{ position: relative; }}
  .pw-wrap input {{ padding-right: 2.75rem; }}
  .toggle {{ position: absolute; top: 50%; right: 0.5rem; transform: translateY(-50%);
             width: 2rem; height: 2rem; padding: 0; margin: 0; display: flex;
             align-items: center; justify-content: center; background: none;
             border: none; cursor: pointer; color: #888; }}
  .toggle:hover {{ color: #ccc; }}
  .toggle svg {{ width: 1.2rem; height: 1.2rem; display: block; }}
  button[type="submit"] {{ margin-top: 0.4rem; width: 100%; padding: 0.7rem;
            background: #7c3aed; border: none; border-radius: 4px;
            color: #fff; font-size: 1rem; cursor: pointer; }}
  button[type="submit"]:hover {{ background: #6d28d9; }}
  .err {{ color: #e07070; font-size: 0.85rem; margin-top: 0.8rem; display: none; }}
  .err.show {{ display: block; }}
  .err.shake {{ animation: shake 0.4s ease-in-out; }}
  .retry {{ margin-top: 0.6rem; width: 100%; padding: 0.65rem;
           background: #333; border: 1px solid #555; border-radius: 4px;
           color: #e8e8e8; font-size: 0.95rem; cursor: pointer; }}
  .status {{ color: #aaa; font-size: 0.85rem; text-align: center; }}
  @keyframes float {{
    0%   {{ transform: translateY(-6px); }}
    50%  {{ transform: translateY(6px); }}
    100% {{ transform: translateY(-6px); }}
  }}
  @keyframes shake {{
    0%, 100% {{ transform: translateX(0); }}
    20%      {{ transform: translateX(-6px); }}
    40%      {{ transform: translateX(6px); }}
    60%      {{ transform: translateX(-4px); }}
    80%      {{ transform: translateX(4px); }}
  }}
</style>
</head>
<body>
<div class="card">
  <div class="hero" aria-hidden="true">👻</div>
  <h1>Ghostship</h1>
  <form id="f" method="post" action="/dashboard/login">
    <input type="hidden" name="next" value="{next_url_escaped}">
    <input type="hidden" name="csrf_token" id="csrf_token" value="">
    <div class="field">
      <label for="k">API Key</label>
      <div class="pw-wrap">
        <input type="password" id="k" name="ga_api_key" autocomplete="current-password" required>
        <button type="button" id="toggle" class="toggle" aria-label="Show API key">
          <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"
               aria-hidden="true"
               stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path>
            <circle cx="12" cy="12" r="3"></circle>
          </svg>
        </button>
      </div>
    </div>
    <button type="submit">Sign in</button>
    <p class="err" id="err" role="alert">Invalid API key.</p>
  </form>
  <p class="status" id="status" role="status" aria-live="polite"></p>
  <button type="button" class="retry" id="retry" hidden>Retry sign in</button>
</div>
<script{nonce_attr}>
  const STORAGE_KEY = 'gs_api_key';
  const f = document.getElementById('f');
  const err = document.getElementById('err');
  const key = document.getElementById('k');
  const toggle = document.getElementById('toggle');
  const csrfField = document.getElementById('csrf_token');
  const status = document.getElementById('status');
  const retry = document.getElementById('retry');
  const submit = f.querySelector('button[type="submit"]');
  let savedKey = null;
  let busy = false;

  function readSavedKey() {{
    try {{ return localStorage.getItem(STORAGE_KEY); }} catch (_e) {{ return null; }}
  }}

  function saveKey(value) {{
    try {{ localStorage.setItem(STORAGE_KEY, value); return true; }} catch (_e) {{ return false; }}
  }}

  function clearSavedKey() {{
    try {{ localStorage.removeItem(STORAGE_KEY); }} catch (_e) {{}}
  }}

  function showFailure(message, retryable) {{
    status.textContent = '';
    err.textContent = message;
    err.classList.add('show');
    err.classList.add('shake');
    f.hidden = false;
    retry.hidden = !(retryable && !!savedKey);
  }}

  // Cookie-echo CSRF (H-1 / TRN-272): read the gs_csrf cookie set by the
  // server on this GET and echo it in the hidden form field before submit.
  // SameSite=Strict on the cookie ensures a cross-origin forged POST cannot
  // attach it; the server compares form field vs cookie value.
  (function () {{
    const match = document.cookie.match(/(?:^|;\\s*)gs_csrf=([^;]+)/);
    if (match) {{ csrfField.value = decodeURIComponent(match[1]); }}
  }})();

  // Password show/hide toggle — switches input type between password and text.
  toggle.addEventListener('click', () => {{
    const showing = key.type === 'text';
    key.type = showing ? 'password' : 'text';
    toggle.setAttribute('aria-label', showing ? 'Show API key' : 'Hide API key');
  }});

  // Re-trigger the shake on each subsequent failure: strip the class once the
  // animation ends so adding it again restarts it.
  err.addEventListener('animationend', () => {{ err.classList.remove('shake'); }});

  async function submitKey(apiKey, automatic) {{
    if (busy) return;
    busy = true;
    submit.disabled = true;
    retry.disabled = true;
    err.classList.remove('show');
    status.textContent = automatic ? 'Restoring your session…' : '';

    // Refresh the CSRF echo immediately before submit in case the cookie was
    // updated (e.g. page loaded, then navigated away and back without reload).
    const match = document.cookie.match(/(?:^|;\\s*)gs_csrf=([^;]+)/);
    if (match) {{ csrfField.value = decodeURIComponent(match[1]); }}
    key.value = apiKey;
    const fd = new FormData(f);
    let r;
    try {{
      r = await fetch('/dashboard/login', {{method:'POST', body: fd}});
    }} catch (_e) {{
      busy = false;
      submit.disabled = false;
      retry.disabled = false;
      showFailure(automatic
        ? 'Sign-in could not reach the server. Your saved key was kept. Check your connection and retry.'
        : 'Sign-in could not reach the server. Check your connection and retry.', automatic);
      return;
    }}

    if (r.ok) {{
      // Persist only after a manual sign-in has been accepted. If browser storage
      // is blocked, continue with the session without claiming it was remembered.
      if (!automatic) {{
        if (saveKey(apiKey)) savedKey = apiKey;
      }}
      // Redirect to the server-sanitised next URL from the JSON response body,
      // not the raw submitted FormData field, so the open-redirect guard in
      // _validate_next_url() is always authoritative.
      let dest = '/';
      try {{ const data = await r.json(); dest = data.next || '/'; }} catch (_e) {{}}
      window.location.href = dest;
      return;
    }}

    busy = false;
    submit.disabled = false;
    retry.disabled = false;
    if (r.status === 401) {{
      // A saved key is stale only when the site explicitly rejects that key.
      if (automatic || (savedKey && apiKey === savedKey)) {{
        clearSavedKey();
        savedKey = null;
      }}
      if (automatic) key.value = '';
      showFailure(automatic ? 'The saved API key was rejected. Sign in again.' : 'Invalid API key.', false);
    }} else if (r.status === 429) {{
      showFailure(automatic
        ? 'Sign-in is rate limited. Your saved key was kept. Retry in a moment or enter a key manually.'
        : 'Sign-in is rate limited. Please retry in a moment.', automatic);
    }} else {{
      showFailure(automatic
        ? 'Sign-in could not be completed. Your saved key was kept. Please retry or enter a key manually.'
        : 'Sign-in could not be completed. Please retry.', automatic);
    }}
  }}

  f.addEventListener('submit', e => {{
    e.preventDefault();
    void submitKey(key.value, false);
  }});

  retry.addEventListener('click', () => {{
    if (!savedKey) return;
    f.hidden = true;
    err.classList.remove('show');
    void submitKey(savedKey, true);
  }});

  savedKey = readSavedKey();
  if (savedKey) {{
    key.value = savedKey;
    f.hidden = true;
    void submitKey(savedKey, true);
  }}
</script>
</body>
</html>"""
        return Response(
            content=html,
            media_type="text/html; charset=utf-8",
            headers={"Set-Cookie": csrf_cookie},
        )
