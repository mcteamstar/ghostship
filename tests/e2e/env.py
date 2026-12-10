"""Single source of truth for the user-facing e2e environment variables.

All ``os.environ`` reads for user-facing e2e variables live here. The rest of
the Python e2e layer (``helpers.py``, ``test_service.py``) imports the resolved
values from this module instead of reading the environment directly.

Five user-facing variables:

- ``GHOSTSHIP_E2E_URL`` — transport under test (default ``http://localhost:64057``)
- ``GHOSTSHIP_E2E_API_KEY`` — bearer token for a keyed transport (default empty)
- ``GHOSTSHIP_E2E_BACKEND`` — ``backend`` or ``backend:profile`` (e.g. ``codex`` or ``codex:supply``)
- ``GHOSTSHIP_E2E_BACKEND_REAUTH`` — boolean flag triggering the interactive
  auth cycle for the backend set in ``GHOSTSHIP_E2E_BACKEND``
- ``GHOSTSHIP_E2E_PODMAN_INSTANCE`` — Podman instance/machine name used to
  resolve the transport's API socket (default ``ghost-academy``)

``GHOSTSHIP_API_KEY`` is the production CLI variable and is deliberately NOT
read here — the e2e suite uses the ``GHOSTSHIP_E2E_API_KEY`` name instead.
"""

import os
import platform
import subprocess

import httpx2 as httpx

# Transport to test against. Unset means the localhost default; tests skip
# cleanly when nothing is reachable at that URL.
E2E_URL = os.environ.get("GHOSTSHIP_E2E_URL", "http://localhost:64057").rstrip("/")

# Bearer token for the transport under test. Empty default: auth-gated test
# classes skip when no key is set. test_service.py deliberately reads
# os.environ["GHOSTSHIP_E2E_API_KEY"] directly instead of this default,
# because that suite requires the key to be present and would not accept a
# silent empty string.
E2E_API_KEY = os.environ.get("GHOSTSHIP_E2E_API_KEY", "")

# Backend (and optional profile) for every crew the suite launches, in the
# single form backend[:profile] — the profile is an optional suffix after the
# first colon (e.g. "codex" or "codex:supply"). Unset means the transport
# default (backends.default).
_raw_backend = os.environ.get("GHOSTSHIP_E2E_BACKEND", "").strip()
if _raw_backend:
    _parts = _raw_backend.split(":", 1)
    E2E_BACKEND = _parts[0] or None
    E2E_BACKEND_PROFILE = _parts[1] if len(_parts) > 1 else None
else:
    E2E_BACKEND = None
    E2E_BACKEND_PROFILE = None

# Boolean opt-in for the interactive backend reauth cycle. Truthiness
# convention: everything except "", "0", and "false" is truthy. Setting this
# without GHOSTSHIP_E2E_BACKEND is a misconfiguration — the ValueError below
# fires at import time, which blocks import of this module and therefore of
# ALL THREE e2e test files (not just the reauth class), making the entire
# suite uncollectable until the environment is corrected.
E2E_BACKEND_REAUTH = (
    os.environ.get("GHOSTSHIP_E2E_BACKEND_REAUTH", "") not in ("", "0", "false")
)
if E2E_BACKEND_REAUTH and not E2E_BACKEND:
    raise ValueError(
        "GHOSTSHIP_E2E_BACKEND_REAUTH is set but GHOSTSHIP_E2E_BACKEND is not — "
        "the reauth cycle needs to know which backend to reauthenticate. "
        "Set GHOSTSHIP_E2E_BACKEND=backend[:profile] or unset "
        "GHOSTSHIP_E2E_BACKEND_REAUTH."
    )


def _resolve_podman_socket(instance: str) -> str:
    """The transport's Podman API socket for the named instance.

    On macOS the dedicated machine forwards its API socket to a host path that
    ``podman machine inspect`` reports; it is the same (rootless) instance the
    transport and crews run in. Elsewhere, or if the lookup fails, derive the
    Linux rootless socket path from the instance name.
    """
    if platform.system() == "Darwin":
        try:
            out = subprocess.run(
                ["podman", "machine", "inspect", instance,
                 "--format", "{{.ConnectionInfo.PodmanSocket.Path}}"],
                capture_output=True, text=True, timeout=10,
            )
            path = out.stdout.strip()
            if out.returncode == 0 and path:
                return path
        except (OSError, subprocess.SubprocessError):
            pass
    return f"/run/user/{os.getuid()}/{instance}/podman.sock"


# Podman instance/machine name the transport runs in. The socket path is
# derived from it per platform above. Override when the transport runs in a
# non-default instance (e.g. the isolated CI lane's per-run prefixed instance).
E2E_PODMAN_SOCKET = _resolve_podman_socket(
    os.environ.get("GHOSTSHIP_E2E_PODMAN_INSTANCE", "ghost-academy")
)


# Probe reachability once at import time so @skipUnless guards work in CI
# without a live portal. E2E_URL defaults to localhost:64057 so tests run
# automatically when a local portal is up; set GHOSTSHIP_E2E_URL explicitly
# to point at a remote host.
def _portal_reachable(url: str) -> bool:
    try:
        resp = httpx.get(f"{url}/health", timeout=3.0)
        return resp.status_code == 200
    except Exception:
        return False


_TRANSPORT_REACHABLE = _portal_reachable(E2E_URL)
