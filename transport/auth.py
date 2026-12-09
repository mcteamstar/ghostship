"""transport/auth.py — ASGI authentication and rate-limit middleware.

Extracted from server.py to improve navigability.  All classes and helpers
in this module are self-contained: they import only from stdlib, security,
and each other.  They do NOT import from lifecycle or server.

Dual-path import pattern (container flat layout vs. local dev package):
    try:
        import auth as _auth              # /app/auth.py  (container)
    except ModuleNotFoundError:
        from transport import auth as _auth   # local dev

The container deploys all transport/*.py files flat under /app, so both
paths must remain importable.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import logging
import os
import re
import threading
from typing import Any

try:
    import security as _security          # container: flat in /app
except ModuleNotFoundError:
    from transport import security as _security  # local dev


# This middleware's log records are part of the transport's observable behaviour
# (operators grep the "transport.server" logger, and tests assert on it), so we
# deliberately keep the original logger name rather than switching to __name__.
logger = logging.getLogger("transport.server")


async def _deny_websocket(scope: dict, send, status_code: int = 401) -> None:
    """Deny a WebSocket handshake without accepting or upgrading it."""
    if "websocket.http.response" in scope.get("extensions", {}):
        body = b"Unauthorized"
        await send({
            "type": "websocket.http.response.start",
            "status": status_code,
            "headers": [
                (b"content-type", b"text/plain; charset=utf-8"),
                (b"content-length", str(len(body)).encode("ascii")),
            ],
        })
        await send({
            "type": "websocket.http.response.body",
            "body": body,
            "more_body": False,
        })
        return
    await send({"type": "websocket.close", "code": 1008})


# ── Bearer token parse helper ─────────────────────────────────────────────────

def _parse_bearer_token(header_value: str) -> str | None:
    """Extract the token from an ``Authorization: Bearer <token>`` header value.

    Returns the token string if the header is well-formed (case-insensitive
    ``Bearer`` scheme, exactly one space, no embedded spaces in the token).
    Returns ``None`` on any malformed or missing input.
    """
    if not header_value:
        return None
    if len(header_value) < 8:
        return None
    if header_value[:7].lower() != "bearer ":
        return None
    token = header_value[7:].strip()
    if not token or " " in token:
        return None
    return token


def _validated_bearer_token(scope: dict, api_key: str) -> str | None:
    """Return the bearer token only when it passes the API-key auth check.

    Both bearer authentication and rate-limit identity classification use this
    helper so malformed, duplicated, missing, or incorrect credentials cannot
    create a separate limiter bucket.
    """
    if not api_key:
        return None
    values = [
        value.decode("latin-1")
        for name, value in scope.get("headers", [])
        if name == b"authorization"
    ]
    if len(values) != 1:
        return None
    token = _parse_bearer_token(values[0])
    if token is None or not hmac.compare_digest(token, api_key):
        return None
    return token


# ── Rate-limit configuration ──────────────────────────────────────────────────
# Per-endpoint sliding-window limits, each overridable via a GA_RATE_LIMIT_*
# env var in "<count>:<window_secs>" format. GA_RATE_LIMIT_ENABLED is the master
# switch (default "true"); state is in-memory and resets on process restart.
# Defaults, keyed by the endpoint name RateLimitMiddleware matches on:
_RATE_LIMIT_DEFAULTS: dict[str, tuple[str, int, int]] = {
    # endpoint_key: (env_var_name, default_count, default_window_secs)
    "login_get": ("GA_RATE_LIMIT_LOGIN_GET", 30, 60),
    "login_post": ("GA_RATE_LIMIT_LOGIN_POST", 5, 300),
    "mcp": ("GA_RATE_LIMIT_MCP", 300, 60),
    "files": ("GA_RATE_LIMIT_FILES", 60, 60),
    "crew_api": ("GA_RATE_LIMIT_CREW_API", 120, 60),
    # /dashboard/auth (forward_auth) is called by Caddy per-request; keep it
    # generous. /dashboard/login (the key check) is more sensitive.
    "dashboard_auth": ("GA_RATE_LIMIT_DASHBOARD_AUTH", 600, 60),
}


# ── Verified client-source and scheme resolution (TRN-389) ────────────────────
#
# Two verified provenance channels feed client attribution and HTTPS detection:
#
# 1. Portal-owned metadata. Caddy overwrites ``X-Ghostship-Client-IP`` and
#    ``X-Ghostship-Scheme`` with the values it observed on every request it
#    proxies to Transport. Transport trusts them only on traffic that also
#    passed the X-Transport-Token gate (``_ga_transport_secret_validated``,
#    set by TransportSecretMiddleware) — a browser-supplied or
#    unvalidated-peer-supplied value is never consumed.
# 2. Configured trusted proxies. Standard ``X-Forwarded-For`` /
#    ``X-Forwarded-Proto`` first hops are honoured only when the socket peer
#    falls within a ``GA_TRUSTED_PROXY_CIDR`` network (H-2 / TRN-272, TRN-339).
#
# Anything else falls back to the socket peer (address) or the direct ASGI
# scheme. Request-volume bucket key construction is deliberately untouched and
# keeps its own TRN-339 resolution in ``RateLimitMiddleware._caller_key``.

_PORTAL_CLIENT_IP_HEADER = b"x-ghostship-client-ip"
_PORTAL_SCHEME_HEADER = b"x-ghostship-scheme"


def _peer_address(scope: dict) -> str | None:
    """Return the socket peer IP from an ASGI scope, or None when absent."""
    client = scope.get("client")
    if client and isinstance(client, (tuple, list)):
        return client[0]
    return None


def _is_trusted_peer(peer: str | None, trusted_proxy_networks) -> bool:
    """True when the peer is a valid IP inside a configured proxy network."""
    if not peer or not trusted_proxy_networks:
        return False
    try:
        peer_address = ipaddress.ip_address(peer)
    except ValueError:
        return False
    return any(peer_address in network for network in trusted_proxy_networks)


def _single_header_value(scope: dict, name: bytes) -> str | None:
    """Return the single raw value for a header, or None when absent or duplicated.

    Duplicates are rejected rather than resolved: a repeated forwarding header
    is either a client forgery or a misbehaving proxy, and neither may choose
    the attribution.
    """
    values = [v for k, v in scope.get("headers", []) if k == name]
    if len(values) != 1:
        return None
    return values[0].decode("latin-1")


def _verified_client_source(scope: dict, trusted_proxy_networks=()) -> str | None:
    """Resolve the verified client source IP for an ASGI scope; None if unavailable.

    Resolution order: validated Portal-owned client identity, then a valid
    first forwarded address from a configured trusted proxy, then the socket
    peer. Malformed or unverified forwarding metadata never wins — the peer
    fallback is stable and derived only from the connection.
    """
    if scope.get("_ga_transport_secret_validated"):
        portal_value = _single_header_value(scope, _PORTAL_CLIENT_IP_HEADER)
        if portal_value is not None:
            try:
                return str(ipaddress.ip_address(portal_value.strip()))
            except ValueError:
                pass  # malformed Portal metadata — fall through to the peer
    peer = _peer_address(scope)
    if _is_trusted_peer(peer, trusted_proxy_networks):
        forwarded = _single_header_value(scope, b"x-forwarded-for")
        if forwarded is not None:
            first = forwarded.split(",", 1)[0].strip()
            try:
                return str(ipaddress.ip_address(first))
            except ValueError:
                pass  # malformed XFF from a trusted peer — fall back to the peer
    return peer


def _verified_request_scheme(scope: dict, trusted_proxy_networks=()) -> str:
    """Return the verified request scheme ("http" or "https").

    Direct ASGI HTTPS is authoritative. A forwarded HTTPS scheme is honoured
    only from validated Portal metadata or a configured trusted proxy; an
    untrusted plaintext peer's ``X-Forwarded-Proto`` never upgrades the
    scheme, so HSTS and redirect decisions follow the actual connection.
    """
    if scope.get("scheme") == "https":
        return "https"
    if scope.get("_ga_transport_secret_validated"):
        portal_scheme = _single_header_value(scope, _PORTAL_SCHEME_HEADER)
        if portal_scheme is not None and portal_scheme.strip().lower() == "https":
            return "https"
    peer = _peer_address(scope)
    if _is_trusted_peer(peer, trusted_proxy_networks):
        forwarded = _single_header_value(scope, b"x-forwarded-proto")
        if forwarded is not None:
            first = forwarded.split(",", 1)[0].strip()
            if first.lower() == "https":
                return "https"
    return "http"


def _request_source(scope_or_request: Any, trusted_proxy_networks=None) -> str | None:
    """Verified client source (IP) for auth attribution; None if unavailable.

    Accepts either an ASGI scope dict or a Starlette Request object; both
    callers resolve identically through ``_verified_client_source`` so the
    bearer throttle, denial audits, and login activity logs attribute a
    request the same way regardless of the caller's entry point.
    """
    # ASGI scope dict
    if isinstance(scope_or_request, dict):
        return _verified_client_source(scope_or_request, trusted_proxy_networks or ())
    # Starlette Request object — resolve from its ASGI scope.
    try:
        scope = getattr(scope_or_request, "scope", None)
        if isinstance(scope, dict):
            return _verified_client_source(scope, trusted_proxy_networks or ())
    except Exception:
        pass
    return None


def _parse_bearer_throttle_var(name: str, default: int) -> int:
    """Parse a GA_BEARER_THROTTLE_* env var as a positive integer.

    On any parse failure the default is returned and a WARNING naming the
    variable is logged. Follows the same style as ``_parse_rate_limit_var``.
    """
    raw = os.environ.get(name)
    if not raw:
        return default
    try:
        value = int(raw)
        if value <= 0:
            raise ValueError("value must be a positive integer")
        return value
    except (ValueError, AttributeError) as e:
        logger.warning(
            "Could not parse %s=%r (expected a positive integer): %s. "
            "Using default %d.",
            name, raw, e, default,
        )
        return default


def _parse_rate_limit_var(
    name: str, default_count: int, default_window: int
) -> tuple[int, int]:
    """Parse a GA_RATE_LIMIT_* env var of the form "<count>:<window_secs>".

    Both fields must be positive integers. On any parse failure the default
    (count, window) is returned and a WARNING naming the variable is logged.
    """
    raw = os.environ.get(name)
    if not raw:
        return default_count, default_window
    try:
        count_str, window_str = raw.split(":", 1)
        count = int(count_str)
        window = int(window_str)
        if count <= 0 or window <= 0:
            raise ValueError("count and window must be positive integers")
        return count, window
    except (ValueError, AttributeError) as e:
        logger.warning(
            "Could not parse %s=%r (expected \"<count>:<window_secs>\", positive "
            "integers): %s. Using default %d:%d.",
            name, raw, e, default_count, default_window,
        )
        return default_count, default_window


def _build_rate_limiters() -> "dict[str, _security.RateLimiter] | None":
    """Build the per-endpoint RateLimiter map from GA_RATE_LIMIT_* env vars.

    Returns None when GA_RATE_LIMIT_ENABLED is "false" (master switch), so the
    caller can skip wrapping RateLimitMiddleware entirely.
    """
    enabled = os.environ.get("GA_RATE_LIMIT_ENABLED", "true").strip().lower()
    if enabled == "false":
        return None
    limiters: dict[str, _security.RateLimiter] = {}
    for endpoint_key, (env_var, dc, dw) in _RATE_LIMIT_DEFAULTS.items():
        count, window = _parse_rate_limit_var(env_var, dc, dw)
        limiters[endpoint_key] = _security.RateLimiter(
            max_requests=count, window_secs=float(window)
        )
    return limiters


# ── AsyncMiddlewareBase ────────────────────────────────────────────────────────

class AsyncMiddlewareBase:
    """Minimal ASGI middleware base.

    Encapsulates the ``if scope["type"] != "http"`` non-HTTP pass-through that
    every HTTP-only middleware repeats as its first line. Subclasses implement
    ``handle_http`` and never see a non-HTTP scope there — WebSocket and
    lifespan scopes are forwarded to ``self.app`` before ``handle_http`` runs.
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        await self.handle_http(scope, receive, send)

    async def handle_http(self, scope, receive, send) -> None:
        raise NotImplementedError


# ── TransportSecretMiddleware ──────────────────────────────────────────────────

class TransportSecretMiddleware(AsyncMiddlewareBase):
    """ASGI middleware enforcing the GA_TRANSPORT_SECRET X-Transport-Token gate.

    When ``transport_secret`` is non-empty, every incoming HTTP request and
    WebSocket handshake must carry exactly one ``X-Transport-Token`` header
    whose value matches ``transport_secret`` (constant-time comparison).
    Invalid requests are denied before any other middleware or route handler.

    This middleware is the outermost gate — it runs before ``BearerAuthMiddleware``
    and ``SecurityHeadersMiddleware``. Crew containers on ``ga-starboard`` can dial
    ``ga-transport``, but they never receive ``GA_TRANSPORT_SECRET`` and therefore
    cannot forge the header.

    When ``transport_secret`` is empty (e.g. dev/test environment without the
    Podman secret) the middleware is a transparent pass-through.

    Lifespan scopes pass through unchanged. WebSocket scopes are authenticated
    before the bearer middleware dispatches them to the dashboard proxy.
    """

    def __init__(self, app, transport_secret: str = "") -> None:
        super().__init__(app)
        self._secret = transport_secret

    def _token_matches(self, scope: dict) -> bool:
        if not self._secret:
            return True
        values = [
            value.decode("latin-1") if isinstance(value, bytes) else str(value)
            for name, value in scope.get("headers", [])
            if name.lower() == b"x-transport-token"
        ]
        return len(values) == 1 and hmac.compare_digest(values[0], self._secret)

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "websocket":
            if not self._token_matches(scope):
                await _deny_websocket(scope, send, status_code=401)
                return
            await self.app(scope, receive, send)
            return
        await super().__call__(scope, receive, send)

    async def handle_http(self, scope, receive, send) -> None:
        if not self._secret:
            await self.app(scope, receive, send)
            return

        if not self._token_matches(scope):
            from starlette.responses import Response
            response = Response(
                content="Unauthorized",
                status_code=401,
                headers={"WWW-Authenticate": "Transport-Token"},
            )
            await response(scope, receive, send)
            return

        # Downstream dashboard auth may trust Portal-owned client metadata only
        # after this outer gate has validated the shared secret.
        scope["_ga_transport_secret_validated"] = True
        await self.app(scope, receive, send)


# ── RateLimitMiddleware ────────────────────────────────────────────────────────

class RateLimitMiddleware(AsyncMiddlewareBase):
    """ASGI middleware enforcing per-endpoint sliding-window rate limits.

    Applied outside ``BearerAuthMiddleware`` so all callers are subject to
    limits, including unauthenticated ``/login`` requests. ``/health`` and
    ``/version`` are unconditionally exempt and never return 429. Non-HTTP ASGI
    scopes (WebSocket, lifespan) pass through unchanged. Paths not covered by
    any registered limiter pass through without a rate check.

    Caller identity is the source IP unless exactly one well-formed bearer
    token matches the configured API key. Only then is the bucket key
    ``SHA-256(token)[:8]:<ip>``; the raw token is never stored in limiter state.
    """

    _EXEMPT: frozenset[str] = frozenset({"/health", "/version"})

    def __init__(self, app, limiters: "dict[str, _security.RateLimiter]", api_key: str = "", trusted_proxy_networks: "list | None" = None) -> None:
        super().__init__(app)
        self._limiters = limiters
        self._api_key = api_key
        # Parsed ip_network objects from GA_TRUSTED_PROXY_CIDR (H-2 / TRN-272).
        # XFF is only trusted when the ASGI client IP falls within one of these
        # networks. Empty list (default) means XFF is never used.
        self._trusted_proxy_networks: list = trusted_proxy_networks or []

    def _caller_key(self, scope: dict, bearer_token: str | None) -> str:
        # Source IP: honour X-Forwarded-For only when the ASGI client IP is
        # within a trusted proxy CIDR (GA_TRUSTED_PROXY_CIDR, H-2 / TRN-272).
        # When the CIDR list is empty (default) or the client is not in it,
        # fall back to the ASGI client IP unconditionally.
        import ipaddress as _ipaddress

        client = scope.get("client")
        asgi_ip: str = client[0] if client else "unknown"

        source_ip: str | None = None
        if self._trusted_proxy_networks and asgi_ip != "unknown":
            try:
                asgi_addr = _ipaddress.ip_address(asgi_ip)
                if any(asgi_addr in net for net in self._trusted_proxy_networks):
                    # Trusted proxy — use XFF first hop.
                    for k, v in scope.get("headers", []):
                        if k == b"x-forwarded-for":
                            source_ip = v.decode("latin-1").split(",")[0].strip()
                            break
            except ValueError:
                pass  # malformed client IP — fall through to ASGI IP

        if source_ip is None:
            source_ip = asgi_ip

        if not bearer_token:
            return source_ip
        # Hash the token so its raw value is never held in limiter state.
        key_prefix = hashlib.sha256(bearer_token.encode()).hexdigest()[:8]
        return f"{key_prefix}:{source_ip}"

    @staticmethod
    def _match_endpoint(method: str, path: str) -> str | None:
        """Return the limiter key for a request, or None if unmatched.

        Priority order: login_post, login_get, files, crew_api, mcp.
        """
        if method == "POST" and (path == "/login" or path.startswith("/login/")):
            return "login_post"
        if method == "GET" and (path == "/login" or path.startswith("/login/")):
            return "login_get"
        if path.startswith("/files/"):
            return "files"
        # /crews/<id>/api and /crews/<id>/api/<sub>
        parts = path.lstrip("/").split("/")
        if len(parts) >= 3 and parts[0] == "crews" and parts[2] == "api":
            return "crew_api"
        # Dashboard auth/login endpoints
        if path in ("/dashboard/login", "/dashboard/auth"):
            return "dashboard_auth"
        if path.startswith("/mcp"):
            return "mcp"
        return None

    async def handle_http(self, scope, receive, send) -> None:
        path = scope.get("path", "")
        if path in self._EXEMPT:
            await self.app(scope, receive, send)
            return
        method = scope.get("method", "")
        endpoint_key = self._match_endpoint(method, path)
        bearer = _validated_bearer_token(scope, self._api_key)
        # Unclassified routes can still reach bearer failure accounting.
        if endpoint_key is None and self._api_key and not bearer:
            endpoint_key = "mcp"
        limiter = self._limiters.get(endpoint_key) if endpoint_key else None
        if limiter is None:
            await self.app(scope, receive, send)
            return

        caller = self._caller_key(scope, bearer)

        if not limiter.record(caller):
            retry_after = str(int(limiter.window_secs)).encode("latin-1")
            await send({
                "type": "http.response.start",
                "status": 429,
                "headers": [
                    [b"content-type", b"text/plain; charset=utf-8"],
                    [b"retry-after", retry_after],
                ],
            })
            await send({
                "type": "http.response.body",
                "body": b"Rate limit exceeded. Retry after " + retry_after + b" seconds.",
            })
            return

        await self.app(scope, receive, send)


# ── BearerAuthMiddleware ───────────────────────────────────────────────────────

class BearerAuthMiddleware(AsyncMiddlewareBase):
    """Pure ASGI middleware enforcing a static bearer API key.

    When ``api_key`` is empty the middleware is a transparent pass-through.
    Otherwise every HTTP request must carry exactly one ``Authorization: Bearer <key>``
    header matching the configured value (constant-time comparison). Rejected
    requests receive 401 with ``WWW-Authenticate: Bearer`` and never reach the
    downstream app. Non-HTTP ASGI scopes pass through unchanged.

    Login/logout routes are also handled here so the inner app (mcp_app) is
    never wrapped in a Starlette router — that would break the MCP lifespan.

    ``routes`` and ``public_routes`` are injected by server.py at construction
    time to avoid importing server.py from this module (which would create a
    cycle).  Each is a ``{(method, path): handler}`` mapping.  Handlers are
    async callables ``(Request) -> Response``.
    """

    def __init__(
        self,
        app,
        api_key: str = "",
        file_app=None,
        routes: "dict[tuple[str, str], Any] | None" = None,
        public_routes: "dict[tuple[str, str], Any] | None" = None,
        trusted_proxy_networks: "list | None" = None,
    ) -> None:
        super().__init__(app)
        self._key = api_key
        self._file_app = file_app
        self._routes: dict[tuple[str, str], Any] = routes if routes is not None else {}
        self._public_routes: dict[tuple[str, str], Any] = public_routes if public_routes is not None else {}
        # Parsed ip_network objects from GA_TRUSTED_PROXY_CIDR (H-2 / TRN-389).
        # Used to verify XFF provenance for bearer lockout and denial audits;
        # Portal-owned identity is verified separately via the transport secret.
        self._trusted_proxy_networks: list = trusted_proxy_networks or []
        # Per-IP bearer failure throttle (H-5). Defaults: 10 failures per
        # 5-minute window, overridable via GA_BEARER_THROTTLE_MAX_FAILURES and
        # GA_BEARER_THROTTLE_WINDOW_SECS. Instance attribute (not a module-level
        # singleton) so each middleware instance has independent state — consistent
        # with DashboardGate._throttle and design decision D1.
        _throttle_max = _parse_bearer_throttle_var("GA_BEARER_THROTTLE_MAX_FAILURES", 10)
        _throttle_window = _parse_bearer_throttle_var("GA_BEARER_THROTTLE_WINDOW_SECS", 300)
        self._bearer_throttle = _security.Throttle(
            max_failures=_throttle_max,
            window_secs=float(_throttle_window),
        )

    # Paths that bypass API-key auth (readiness probes, etc.)
    _PUBLIC_PATHS: set[str] = {"/health"}

    async def __call__(self, scope, receive, send) -> None:
        # WebSocket upgrades for /crews/<id>/ui/<path> are proxied to the crew
        # gateway with the session cookie injected. The transport bearer check
        # applies to HTTP scopes only, so WS is dispatched here before
        # AsyncMiddlewareBase forwards other non-HTTP scopes downstream. The WS
        # handler validates the dashboard session and Origin itself.
        if scope["type"] == "websocket":
            _ws_parts = scope.get("path", "").lstrip("/").split("/")
            if (
                len(_ws_parts) >= 3
                and _ws_parts[0] == "crews"
                and _ws_parts[2] == "ui"
            ):
                # Delegate to the registered ws_proxy handler if present.
                # The WS handler lives in public_routes (no bearer auth needed —
                # the handler validates the gs_session itself). Check both dicts.
                ws_handler = self._public_routes.get(
                    ("WS", "/crews/*/ui")
                ) or self._routes.get(("WS", "/crews/*/ui"))
                if ws_handler is not None:
                    await ws_handler(scope, receive, send)
                    return
            await self.app(scope, receive, send)
            return
        # HTTP scopes -> handle_http; other non-HTTP scopes pass through.
        await super().__call__(scope, receive, send)

    async def handle_http(self, scope, receive, send) -> None:
        """Dispatch an HTTP request through the auth pipeline.

        Order: public routes (no auth) -> presigned file app -> authenticated
        dispatch (bearer validation + downstream/route/proxy dispatch). Each
        stage returns True once it has produced a response; the first match
        wins.
        """
        if await self._dispatch_public_route(scope, receive, send):
            return
        if await self._dispatch_file(scope, receive, send):
            return
        await self._dispatch_authenticated(scope, receive, send)

    async def _dispatch_public_route(self, scope, receive, send) -> bool:
        """Serve a registered public route without any authentication check.

        Returns True if a public route handled the request.
        Supports exact path keys, the ``/crews/*/ui`` wildcard pattern (crew UI
        paths are bearer-exempt; the handler validates the gs_session), and the
        ``POST /crews/*/captain/stop`` crew-internal self-cancel endpoint (the
        handler validates the crew's dashboard session cookie itself, so it is
        bearer-exempt but not unauthenticated).
        """
        from starlette.requests import Request

        public_handler = self._public_routes.get((scope["method"], scope["path"]))
        if public_handler is not None:
            request = Request(scope, receive)
            response = await public_handler(request)
            await response(scope, receive, send)
            return True

        # Pattern match for /crews/{id}/ui[/{path}] — the handler enforces the
        # dashboard session gate for both Portal and direct internal callers.
        _path = scope["path"]
        _parts = _path.lstrip("/").split("/")
        if len(_parts) >= 3 and _parts[0] == "crews" and _parts[2] == "ui":
            ui_handler = self._public_routes.get(("GET", "/crews/*/ui"))
            if ui_handler is not None:
                request = Request(scope, receive)
                response = await ui_handler(request)
                await response(scope, receive, send)
                return True

        # Pattern match for /internal/crews/{id}/agents (TRN-304) — transport-secret-only,
        # no bearer key required. Consumed by ga-radar.
        if (
            scope["method"] == "GET"
            and len(_parts) == 4
            and _parts[0] == "internal"
            and _parts[1] == "crews"
            and _parts[3] == "agents"
        ):
            agents_handler = self._public_routes.get(("GET", "/internal/crews/*/agents"))
            if agents_handler is not None:
                request = Request(scope, receive)
                response = await agents_handler(request)
                await response(scope, receive, send)
                return True

        # Per-crew Radar reads — transport-secret-only, with no bearer key required.
        if (
            scope["method"] == "GET"
            and len(_parts) == 4
            and _parts[0] == "internal"
            and _parts[1] == "crews"
            and _parts[3] in ("mail-subjects", "mail-history", "bots")
        ):
            radar_handler = self._public_routes.get(("GET", f"/internal/crews/*/{_parts[3]}"))
            if radar_handler is not None:
                request = Request(scope, receive)
                response = await radar_handler(request)
                await response(scope, receive, send)
                return True

        # Pattern match for POST /internal/crews/{id}/auth/refresh (TRN-367) — transport-secret-only,
        # no bearer key required. Consumed by ga-radar on behalf of a portal session.
        if (
            scope["method"] == "POST"
            and len(_parts) == 5
            and _parts[0] == "internal"
            and _parts[1] == "crews"
            and _parts[3] == "auth"
            and _parts[4] == "refresh"
        ):
            refresh_handler = self._public_routes.get(("POST", "/internal/crews/*/auth/refresh"))
            if refresh_handler is not None:
                request = Request(scope, receive)
                response = await refresh_handler(request)
                await response(scope, receive, send)
                return True

        # Pattern match for TRN-413 bot report-grant routes — 6-segment
        # /internal/crews/{id}/bots/{role}/report-grant  (POST)
        # /internal/crews/{id}/bots/{role}/reports        (GET)
        # Both are transport-secret-only, no bearer key required. Consumed by ga-radar.
        if (
            len(_parts) == 6
            and _parts[0] == "internal"
            and _parts[1] == "crews"
            and _parts[3] == "bots"
        ):
            if scope["method"] == "POST" and _parts[5] == "report-grant":
                grant_handler = self._public_routes.get(
                    ("POST", "/internal/crews/*/bots/*/report-grant")
                )
                if grant_handler is not None:
                    request = Request(scope, receive)
                    response = await grant_handler(request)
                    await response(scope, receive, send)
                    return True
            if scope["method"] == "GET" and _parts[5] == "reports":
                reports_handler = self._public_routes.get(
                    ("GET", "/internal/crews/*/bots/*/reports")
                )
                if reports_handler is not None:
                    request = Request(scope, receive)
                    response = await reports_handler(request)
                    await response(scope, receive, send)
                    return True

        return False

    async def _dispatch_crew_auth_refresh(self, scope, receive, send) -> bool:
        """Serve ``POST /crews/{id}/auth/refresh`` (operator credential refresh, TRN-367).

        Returns True once a response has been sent: the registered handler's, or
        405 for any other method on this path so it never falls through to the
        MCP app. Callers invoke it only after bearer validation, or when no API
        key is configured.
        """
        from starlette.requests import Request
        from starlette.responses import PlainTextResponse

        parts = scope["path"].lstrip("/").split("/")
        if not (
            len(parts) == 4
            and parts[0] == "crews"
            and parts[2] == "auth"
            and parts[3] == "refresh"
        ):
            return False
        if scope["method"] != "POST":
            response = PlainTextResponse(
                "Method Not Allowed", status_code=405, headers={"Allow": "POST"},
            )
            await response(scope, receive, send)
            return True
        handler = self._routes.get(("POST", "/crews/*/auth/refresh"))
        if handler is None:
            return False
        request = Request(scope, receive)
        response = await handler(request)
        await response(scope, receive, send)
        return True

    async def _dispatch_file(self, scope, receive, send) -> bool:
        """Pass presigned-URL /files/ requests to the file app (bypasses API key).

        Returns True if the file app handled the request.

        NOTE: The Bearer API-key check is intentionally bypassed for ALL
        ``/files/`` requests here.  Presigned URLs (``evac``/``supply``) are
        self-authenticating via their ``sig`` + ``expires`` query parameters;
        the presigned token verifier inside the file app is the sole auth gate
        for these requests.  Do NOT add a Bearer check here — an external
        caller fetching a presigned URL will not have the API key, and that is
        by design.  See ``docs/architecture.md`` and the ``file-transfer-security``
        spec for the security contract.
        """
        if self._file_app and scope["path"].startswith("/files/"):
            await self._file_app(scope, receive, send)
            return True
        return False

    async def _dispatch_authenticated(self, scope, receive, send) -> None:
        """Bearer-token validation followed by route / crew-proxy dispatch.

        Handles both the disabled (empty ``api_key``) path and the enforced
        path, mirroring the pre-refactor control flow exactly.
        """
        from starlette.requests import Request

        if not self._key:
            # No API key — still need to check login/logout routes
            handler = self._routes.get((scope["method"], scope["path"]))
            if handler is not None:
                request = Request(scope, receive)
                response = await handler(request)
                await response(scope, receive, send)
                return
            # Portal (ga-portal) owns all dashboard port bindings.
            # Per-port proxy is intentionally gone.
            # Crew proxy routes (no auth required when GA_API_KEY unset)
            _path = scope["path"]
            _parts = _path.lstrip("/").split("/")
            if len(_parts) >= 3 and _parts[0] == "crews" and _parts[2] == "ui":
                ui_proxy = self._routes.get(("GET", "/crews/*/ui"))
                if ui_proxy is not None:
                    request = Request(scope, receive)
                    response = await ui_proxy(request)
                    await response(scope, receive, send)
                    return
            if len(_parts) >= 4 and _parts[0] == "crews" and _parts[2] == "api":
                api_proxy = self._routes.get(("GET", "/crews/*/api"))
                if api_proxy is not None:
                    request = Request(scope, receive)
                    response = await api_proxy(request)
                    await response(scope, receive, send)
                    return
            # POST/DELETE /crews/{id}/dashboard
            if (
                len(_parts) == 3
                and _parts[0] == "crews"
                and _parts[2] == "dashboard"
            ):
                request = Request(scope, receive)
                if scope["method"] == "POST":
                    dash_post = self._routes.get(("POST", "/crews/*/dashboard"))
                    if dash_post is not None:
                        response = await dash_post(request)
                        await response(scope, receive, send)
                        return
                elif scope["method"] == "DELETE":
                    dash_delete = self._routes.get(("DELETE", "/crews/*/dashboard"))
                    if dash_delete is not None:
                        response = await dash_delete(request)
                        await response(scope, receive, send)
                        return
                else:
                    from starlette.responses import PlainTextResponse
                    response = PlainTextResponse("Method Not Allowed", status_code=405)
                    await response(scope, receive, send)
                    return
            # POST /crews/{id}/auth/refresh (TRN-367)
            if await self._dispatch_crew_auth_refresh(scope, receive, send):
                return
            await self.app(scope, receive, send)
            return

        # Allow public paths through without auth (health probes, etc.)
        if scope["path"] in self._PUBLIC_PATHS:
            handler = self._routes.get((scope["method"], scope["path"]))
            if handler is not None:
                request = Request(scope, receive)
                response = await handler(request)
                await response(scope, receive, send)
                return

        # Throttle check (H-5): before touching the token, check whether the
        # source IP has exceeded the failure window. This is evaluated only when
        # auth is enabled (self._key is non-empty). Checking before HMAC avoids
        # a timing oracle — consistent with DashboardGate.handle_login_post.
        # TRN-389: attribution uses the verified client source — Portal-owned
        # identity after secret validation, a trusted-proxy XFF first hop, or
        # the socket peer — never an unverified forwarded header.
        source_ip = _request_source(scope, self._trusted_proxy_networks) or "unknown"
        if self._bearer_throttle.is_locked("bearer", source_ip):
            retry_after = str(int(self._bearer_throttle.window_secs)).encode("latin-1")
            await send({
                "type": "http.response.start",
                "status": 429,
                "headers": [
                    [b"content-type", b"text/plain; charset=utf-8"],
                    [b"retry-after", retry_after],
                ],
            })
            await send({
                "type": "http.response.body",
                "body": b"Too many failed authentication attempts. Retry after "
                        + retry_after + b" seconds.",
            })
            return

        # Reuse the same credential check used to classify rate-limit identity.
        token = _validated_bearer_token(scope, self._key)
        if token is None:
            self._bearer_throttle.record_failure("bearer", source_ip)
            await self._reject(send, scope)
            return

        # Auth passed — record success to reset the throttle counter.
        self._bearer_throttle.record_success("bearer", source_ip)

        # Check login/logout routes before falling through to MCP
        handler = self._routes.get((scope["method"], scope["path"]))
        if handler is not None:
            request = Request(scope, receive)
            response = await handler(request)
            await response(scope, receive, send)
            return

        # Portal (ga-portal) owns all dashboard port bindings.
        # Per-port proxy is intentionally gone.

        # Crew UI proxy — /crews/<id>/ui and /crews/<id>/ui/<path>
        # Dispatch after auth passes so GA_API_KEY enforcement applies.
        path = scope["path"]
        path_parts = path.lstrip("/").split("/")
        if (
            len(path_parts) >= 3
            and path_parts[0] == "crews"
            and path_parts[2] == "ui"
        ):
            ui_proxy = self._routes.get(("GET", "/crews/*/ui"))
            if ui_proxy is not None:
                request = Request(scope, receive)
                response = await ui_proxy(request)
                await response(scope, receive, send)
                return

        # Crew API proxy — /crews/<id>/api/<path>
        if (
            len(path_parts) >= 4
            and path_parts[0] == "crews"
            and path_parts[2] == "api"
        ):
            api_proxy = self._routes.get(("GET", "/crews/*/api"))
            if api_proxy is not None:
                request = Request(scope, receive)
                response = await api_proxy(request)
                await response(scope, receive, send)
                return

        # POST/DELETE /crews/{id}/dashboard (keyed path — auth already passed above)
        if (
            len(path_parts) == 3
            and path_parts[0] == "crews"
            and path_parts[2] == "dashboard"
        ):
            from starlette.responses import PlainTextResponse
            request = Request(scope, receive)
            if scope["method"] == "POST":
                dash_post = self._routes.get(("POST", "/crews/*/dashboard"))
                if dash_post is not None:
                    response = await dash_post(request)
                    await response(scope, receive, send)
                    return
            elif scope["method"] == "DELETE":
                dash_delete = self._routes.get(("DELETE", "/crews/*/dashboard"))
                if dash_delete is not None:
                    response = await dash_delete(request)
                    await response(scope, receive, send)
                    return
            else:
                response = PlainTextResponse("Method Not Allowed", status_code=405)
                await response(scope, receive, send)
                return

        # POST /crews/{id}/auth/refresh (TRN-367) — bearer already validated above.
        if await self._dispatch_crew_auth_refresh(scope, receive, send):
            return

        await self.app(scope, receive, send)

    async def _reject(self, send, scope=None) -> None:
        # Audit the authorization denial. No token value is ever included —
        # only outcome, verified source, and timestamp. TRN-389: the audit
        # source uses the same verified resolution as the bearer throttle, so
        # an unverified forwarded header cannot shape the audit trail.
        try:
            source = None
            if scope is not None:
                source = _request_source(scope, self._trusted_proxy_networks)
            _security.audit_auth_event(
                action="api_request", outcome="denied", account=None,
                source=source, emit=logger.info,
            )
        except Exception:
            pass
        await send({
            "type": "http.response.start",
            "status": 401,
            "headers": [
                [b"www-authenticate", b"Bearer"],
                [b"content-type", b"text/plain; charset=utf-8"],
            ],
        })
        await send({
            "type": "http.response.body",
            "body": b"Unauthorized",
        })


# ── SecurityHeadersMiddleware ──────────────────────────────────────────────────

class SecurityHeadersMiddleware:
    """ASGI middleware enforcing transport-security guarantees.

    - Redirects plaintext HTTP to HTTPS with a 301 when the redirect is enabled
      (staged rollout: off until the monitored plaintext window + client notice
      is complete).
    - Emits the baseline security headers on every response
      (``X-Content-Type-Options: nosniff``, clickjacking protection, and a
      Content-Security-Policy) and, on HTTPS responses, an HSTS header with a
      non-zero max-age.

    HTTPS is detected from the ASGI scheme or a verified forwarded scheme
    (TRN-389): Portal-owned ``X-Ghostship-Scheme`` after transport-secret
    validation, or ``X-Forwarded-Proto`` from a configured trusted proxy.
    An untrusted peer's forwarded scheme never upgrades the connection.
    """

    def __init__(
        self,
        app,
        *,
        enable_headers: bool = True,
        enforce_redirect: bool = False,
        csp_enforce: bool = False,
        trusted_proxy_networks: "list | None" = None,
    ) -> None:
        self.app = app
        self._enable_headers = enable_headers
        self._enforce_redirect = enforce_redirect
        self._csp_enforce = csp_enforce
        # Parsed ip_network objects from GA_TRUSTED_PROXY_CIDR (H-2 / TRN-389).
        self._trusted_proxy_networks: list = trusted_proxy_networks or []

    def _is_https(self, scope) -> bool:
        return (
            _verified_request_scheme(scope, self._trusted_proxy_networks) == "https"
        )

    @staticmethod
    def _host(scope) -> str:
        for k, v in scope.get("headers", []):
            if k == b"host":
                return v.decode("latin-1")
        server = scope.get("server") or ("localhost", None)
        return server[0]

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        https = self._is_https(scope)

        # Log plaintext HTTP traffic.
        # HTTPS redirect is disabled (Caddy owns redirects); log plaintext hits
        # for visibility.
        if not https and scope.get("path") != "/health":
            # TRN-389: the plaintext-hit log attributes the verified source,
            # not a client-supplied forwarding header.
            source = _verified_client_source(scope, self._trusted_proxy_networks)
            logger.info(
                "plaintext HTTP hit: method=%s path=%s source=%s",
                scope.get("method", "?"),
                scope.get("path", "/"),
                source or "-",
            )

        # Plaintext → HTTPS 301 redirect (staged; skip health probes).
        if self._enforce_redirect and not https and scope.get("path") != "/health":
            host = self._host(scope)
            path = scope.get("path", "/")
            qs = scope.get("query_string", b"")
            # Strip control characters from all Location components to prevent
            # CRLF injection in the redirect header.
            host = re.sub(r"[\x00-\x1f\x7f]", "", host)
            path = re.sub(r"[\x00-\x1f\x7f]", "", path)
            target = f"https://{host}{path}"
            if qs:
                sanitised = re.sub(r"[\x00-\x1f\x7f]", "", qs.decode("latin-1"))
                target += "?" + sanitised
            await send({
                "type": "http.response.start",
                "status": 301,
                "headers": [
                    (b"location", target.encode("latin-1")),
                    (b"content-length", b"0"),
                ],
            })
            await send({"type": "http.response.body", "body": b""})
            return

        if not self._enable_headers:
            await self.app(scope, receive, send)
            return

        nonce = _security.generate_csp_nonce()
        scope["csp_nonce"] = nonce

        extra = _security.security_headers(
            https=https,
            csp_report_only=not self._csp_enforce,
            nonce=nonce,
        )

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {k.lower() for k, _ in headers}
                for name, value in extra:
                    if name not in present:
                        headers.append((name, value))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_wrapper)
