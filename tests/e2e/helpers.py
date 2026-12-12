"""Shared helpers for the Ghost Academy e2e test suite."""

import json
import time

import httpx2 as httpx

# Environment variables are declared once in tests.e2e.env; this module
# re-exports the names the test modules consume.
from tests.e2e import env

GHOSTSHIP_E2E_URL = env.E2E_URL
GHOSTSHIP_E2E_API_KEY = env.E2E_API_KEY
# Optional agent backend ("kiro", "claude", "codex") for every crew the suite
# launches. Unset means the transport default (backends.default).
GHOSTSHIP_E2E_BACKEND = env.E2E_BACKEND
# Optional agent backend profile (e.g. "supply") for every crew the suite
# launches. Pairs with GHOSTSHIP_E2E_BACKEND.
GHOSTSHIP_E2E_BACKEND_PROFILE = env.E2E_BACKEND_PROFILE

# Compatibility alias — the user-facing variable is now
# GHOSTSHIP_E2E_PODMAN_INSTANCE (an instance name; env.py derives the socket
# path from it). Kept so existing imports of GHOSTSHIP_PODMAN_SOCKET, e.g.
# test_transport_e2e_extended.py's @skipUnless(os.path.exists(...)) guard,
# keep working.
GHOSTSHIP_PODMAN_SOCKET = env.E2E_PODMAN_SOCKET

_TRANSPORT_REACHABLE = env._TRANSPORT_REACHABLE
_SKIP_REASON = f"portal not reachable at {env.E2E_URL}"


def mcp_call(tool: str, *, api_key: str = env.E2E_API_KEY, **kwargs) -> dict:
    """POST a JSON-RPC tool call to /mcp, parse the SSE envelope, return result dict.

    The transport uses Streamable HTTP (MCP spec): a plain POST returns an SSE
    response with a single ``event: message`` frame containing the JSON-RPC
    response. This helper peels off the SSE envelope and returns the parsed
    result dict, or ``{"error": <text>}`` when ``isError: true``.
    """
    if tool == "launch" and env.E2E_BACKEND and "backend" not in kwargs:
        kwargs["backend"] = env.E2E_BACKEND
    if tool == "launch" and env.E2E_BACKEND_PROFILE and "profile" not in kwargs:
        kwargs["profile"] = env.E2E_BACKEND_PROFILE

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {
        "jsonrpc": "2.0",
        "method": "tools/call",
        "params": {"name": tool, "arguments": kwargs},
        "id": 1,
    }

    resp = httpx.post(
        f"{GHOSTSHIP_E2E_URL}/mcp",
        json=payload,
        headers=headers,
        timeout=120.0,
    )
    resp.raise_for_status()

    # Parse SSE envelope: find the "data: {...}" line
    data_line = None
    for line in resp.text.splitlines():
        if line.startswith("data:"):
            data_line = line[len("data:"):].strip()
            break

    if data_line is None:
        raise ValueError(f"No data line in SSE response: {resp.text!r}")

    rpc = json.loads(data_line)
    if "error" in rpc:
        raise RuntimeError(f"MCP error: {rpc['error']}")

    mcp_result = rpc["result"]
    content = mcp_result.get("content", [])
    text = content[0]["text"] if content else ""

    # isError=true means the transport returned a plain-text error message
    if mcp_result.get("isError"):
        return {"error": text}

    if not text:
        return {}

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Surface non-JSON error text clearly
        return {"error": text}


def is_error(result: dict) -> bool:
    """Return True if the result contains a transport-level error."""
    return "error" in result


# ── Podman helpers ────────────────────────────────────────────────────────────
# These talk directly to the Podman socket used by the transport.  They are
# needed for tests that must manipulate container state in ways that have no
# MCP tool equivalent (e.g. stopping a container without nuking it).
# They require the Podman socket (env.E2E_PODMAN_SOCKET, derived from
# GHOSTSHIP_E2E_PODMAN_INSTANCE) to be reachable from the test runner.


# Versioned libpod prefix, matching transport/podman.py. Some Podman sockets
# (for example a podman-machine API socket on macOS) answer the unversioned
# /libpod/... paths with 404, which the helpers below used to read as
# "stopped" / "not running", so stopped-crew tests passed without stopping
# anything.
PODMAN_API_PREFIX = "/v4.0.0"


def _podman_client(socket: str = GHOSTSHIP_PODMAN_SOCKET) -> httpx.Client:
    """Return an httpx.Client configured to talk to a Podman Unix socket."""
    transport = httpx.HTTPTransport(uds=socket)
    return httpx.Client(transport=transport, base_url="http://localhost")


def container_stop(container: str, timeout: int = 10) -> None:
    """Stop a container via the Podman REST API (POST /libpod/containers/{name}/stop).

    ``timeout`` is the seconds Podman waits for a graceful SIGTERM before
    sending SIGKILL. Treats 204 (stopped) and 304 (already stopped) as success.
    Raises on anything else, including 404: a missing container means the
    test's precondition is broken, not that the stop worked.
    """
    with _podman_client() as client:
        resp = client.post(
            f"{PODMAN_API_PREFIX}/libpod/containers/{container}/stop",
            params={"t": timeout},
            timeout=30.0,
        )
        if resp.status_code not in (204, 304):
            raise RuntimeError(
                f"container_stop({container!r}) failed: HTTP {resp.status_code} {resp.text[:200]}"
            )


def container_is_running(container: str) -> bool:
    """Return True if the named container's Podman state is 'running'.

    Returns False for a stopped container or one that doesn't exist (404).
    Raises on any other response, so a broken socket can't look like "stopped".
    """
    with _podman_client() as client:
        resp = client.get(f"{PODMAN_API_PREFIX}/libpod/containers/{container}/json", timeout=10.0)
        if resp.status_code == 404:
            return False
        resp.raise_for_status()
        return resp.json().get("State", {}).get("Status") == "running"


def wait_until_stopped(container: str, timeout: int = 30) -> bool:
    """Poll until the container is no longer running or ``timeout`` elapses.

    Returns True if the container stopped within the timeout, False otherwise.
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not container_is_running(container):
            return True
        time.sleep(1)
    return False
