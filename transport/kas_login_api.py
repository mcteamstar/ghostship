"""Client for a login container's KAS sign-in routes (TRN-440 section 4).

KiroCrew 0.17.x signs the engine in through its gateway's owner-gated
``/api/kas-login`` routes, which replace the kiro-cli PTY flow. This module is
the transport's HTTP client for those routes. It owns no state: the caller holds
the login container's base URL and owner cookie, and the pending ``login_id``.

Routes used (verified against the 0.17.1 image, dashboard/handlers/kas_login.py):

- ``POST /api/kas-login/device``  {provider, start_url?, region?}
- ``POST /api/kas-login/poll``    {login_id, profile_arn?}
- ``POST /api/kas-login/cancel``  {login_id}
- ``GET  /api/kas-login``         sign-in state
"""
from __future__ import annotations

import re
import urllib.parse
from typing import Any

import httpx2 as httpx

# Ghostship's sign-in method names map to the gateway's provider names.
PROVIDER_FOR_METHOD = {"builder-id": "builder_id", "identity-center": "idc"}

_TIMEOUT_SECS = 15.0


class KasLoginError(Exception):
    """The gateway refused a request, or could not be reached."""

    def __init__(self, message: str, *, status: int | None = None, code: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.code = code


def _client(base_url: str, cookie: str) -> httpx.Client:
    # Like every transport call to a crew gateway (crew_gateway.py), send the
    # cookie with the gateway's own URL as Origin: the gateway checks the origin
    # of state-changing requests.
    base = base_url.rstrip("/")
    return httpx.Client(
        base_url=base,
        cookies={"mc_token_5476": cookie},
        headers={"Origin": base},
        timeout=_TIMEOUT_SECS,
    )


def _check(resp: httpx.Response) -> dict[str, Any]:
    try:
        body = resp.json()
    except ValueError:
        body = {}
    if resp.status_code >= 400:
        message = body.get("error") if isinstance(body, dict) else None
        raise KasLoginError(
            message or f"gateway returned HTTP {resp.status_code}",
            status=resp.status_code,
            code=(body.get("code", "") if isinstance(body, dict) else ""),
        )
    if not isinstance(body, dict):
        raise KasLoginError("gateway returned a non-object response", status=resp.status_code)
    return body


def _call(method: str, base_url: str, cookie: str, path: str,
          json: dict | None = None) -> dict[str, Any]:
    try:
        with _client(base_url, cookie) as client:
            resp = client.request(method, path, json=json)
    except httpx.HTTPError as exc:
        raise KasLoginError(f"gateway unreachable: {exc.__class__.__name__}") from None
    return _check(resp)


# Identity Center start URLs the transport accepts (TRN-447, design D4): https on an
# awsapps.com host (commercial portals and the GovCloud classic form
# start.us-gov-home.awsapps.com), or a GovCloud (US) access portal, which uses
# <instance>.portal.<region>.app.aws. Any other host is refused before a container starts.
START_URL_RULE = (
    "The Identity Center start URL must be an https URL on awsapps.com, "
    "or on a GovCloud (US) access portal (<instance>.portal.us-gov-<region>.app.aws)."
)
_GOVCLOUD_PORTAL_HOST = re.compile(r"[a-z0-9-]+\.portal\.us-gov-(?:west|east)-1\.app\.aws")


def validate_start_url(start_url: object) -> str | None:
    """Return why an Identity Center *start_url* is refused, or None when it is allowed."""
    if not isinstance(start_url, str) or not start_url:
        return START_URL_RULE
    try:
        parts = urllib.parse.urlsplit(start_url)
        host = (parts.hostname or "").lower()
    except ValueError:
        return START_URL_RULE
    if parts.scheme != "https" or not host:
        return START_URL_RULE
    if host == "awsapps.com" or host.endswith(".awsapps.com"):
        return None
    if _GOVCLOUD_PORTAL_HOST.fullmatch(host):
        return None
    return START_URL_RULE


def begin_device(base_url: str, cookie: str, *, method: str,
                 start_url: str = "", region: str = "") -> dict[str, Any]:
    """Start a device sign-in. Returns login_id, user_code, verification_uri_complete, expires_at.

    *method* is ``builder-id`` or ``identity-center``. An Identity Center sign-in
    needs a start URL that passes ``validate_start_url``. The region is sent when
    given. The transport's sign-in route requires it (TRN-447 D2).
    """
    provider = PROVIDER_FOR_METHOD.get(method)
    if provider is None:
        raise KasLoginError(f"unknown sign-in method: {method!r}", code="invalid_provider")
    body: dict[str, Any] = {"provider": provider}
    if provider == "idc":
        if not start_url:
            raise KasLoginError("identity-center sign-in needs a start URL", code="missing_start_url")
        refusal = validate_start_url(start_url)
        if refusal:
            raise KasLoginError(refusal, code="invalid_start_url")
        body["start_url"] = start_url
        if region:
            body["region"] = region
    result = _call("POST", base_url, cookie, "/api/kas-login/device", json=body)
    for key in ("login_id", "user_code", "verification_uri_complete"):
        if not result.get(key):
            raise KasLoginError(f"gateway device response has no {key}")
    return result


def poll(base_url: str, cookie: str, login_id: str, *,
         profile_arn: str = "") -> dict[str, Any]:
    """One non-blocking poll. ``status`` is pending, choose_profile, authorized, expired or error.

    Pass *profile_arn* to answer a ``choose_profile`` status. The raw response is
    returned, so the caller can read the offered profiles.
    """
    body: dict[str, Any] = {"login_id": login_id}
    if profile_arn:
        body["profile_arn"] = profile_arn
    return _call("POST", base_url, cookie, "/api/kas-login/poll", json=body)


def cancel(base_url: str, cookie: str, login_id: str) -> bool:
    """Abandon a pending sign-in. Returns True when the gateway acknowledged it."""
    result = _call("POST", base_url, cookie, "/api/kas-login/cancel", json={"login_id": login_id})
    return bool(result.get("ok"))


def status(base_url: str, cookie: str) -> dict[str, Any]:
    """The gateway's sign-in state (authenticated, usable, expires_at, ...)."""
    return _call("GET", base_url, cookie, "/api/kas-login")
