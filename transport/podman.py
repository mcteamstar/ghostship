"""Podman client — PodmanClient class, ContainerRuntime ABC, HTTP clients,
memory helpers, and the _podman singleton.

The shared HTTP clients (_http, _async_http) live here because they are owned
by this module. Proxy handlers in server.py import them from here.
"""

from __future__ import annotations

import atexit
import asyncio
import json
import logging
import os
import secrets
import socket
import sys
import threading
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Iterable

import httpx2 as httpx

try:
    from pickup_budget import bounded_timeout
except ModuleNotFoundError:
    from .pickup_budget import bounded_timeout

try:
    from config import Config  # container: flat /app/
except ImportError:
    from transport.config import Config

cfg = Config.from_env()

PODMAN_SOCK = cfg.podman_socket
KIRO_WORKSPACE_ROOT = "/home/kirocrew/workplace/kirocrew-workspace"

# Worker sidecar — the transport's disposable utility container for
# reading files/bundles/diffs from STOPPED crew volumes without waking the
# crew. Built by install.sh from crews/_worker/. The crew workspace volume is
# mounted read-only at WORKER_MOUNT; worker commands operate under that path.
WORKER_IMAGE = "localhost/gs-worker:latest"
WORKER_MOUNT = "/workspace"
BUNDLE_STORAGE_ROOT = "/tmp/ga-bundle-storage"

# CREW_VOLUME_PREFIX canonical home is transport/constants.py.
# constants.py is a zero-dependency leaf, so importing it here is cycle-safe.
try:
    from constants import CREW_VOLUME_PREFIX  # container: flat /app/
except ModuleNotFoundError:
    from transport.constants import CREW_VOLUME_PREFIX  # local dev

logger = logging.getLogger(__name__)


class WorkerImageMissing(RuntimeError):
    """Raised when the worker image (localhost/gs-worker:latest) is not present."""


class ArchivePathNotFound(RuntimeError):
    """Raised when the Podman archive API returns HTTP 404 for a path.

    The API returns 404 both for a missing path inside a container and for a
    missing container, so callers must confirm the container exists before
    treating this as an absent path.
    """


class WorkerCommandError(RuntimeError):
    """Raised when a worker command exits non-zero.

    Carries the exit code and captured output so callers can map it to the
    right HTTP status (e.g. a `cat` non-zero → 404 file-not-found, a git
    failure → 500 with git stderr).
    """

    def __init__(self, exit_code: int, output: str) -> None:
        self.exit_code = exit_code
        self.output = output
        super().__init__(
            f"worker command exited {exit_code}: {output.strip() or '(no output)'}"
        )

# ── Shared HTTP clients ───────────────────────────────────────────────────────

_http = httpx.Client(timeout=60.0)
# Async client used exclusively by the proxy handlers. The synchronous _http
# client is reserved for MCP tool functions that run in Starlette's threadpool
# executor. Using an async client here avoids blocking the event loop while
# streaming potentially large proxy response bodies.
_async_http = httpx.AsyncClient(timeout=60.0)

atexit.register(_http.close)


def _close_async_http() -> None:
    """Close the async HTTP client on interpreter exit (best-effort).

    httpx2's AsyncClient exposes only the coroutine ``aclose()`` — there is no
    synchronous close path — so we must drive it on an event loop. At interpreter
    exit no loop is running, so we spin up a short-lived one to drain the
    connection pool. If a loop is unexpectedly already running (or aclose fails),
    we swallow the error: this is best-effort cleanup on the way out.
    """
    try:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            # No running loop (the normal atexit case) — safe to run our own.
            asyncio.run(_async_http.aclose())
    except Exception:
        pass


atexit.register(_close_async_http)


# ── ContainerRuntime ABC ─────────────────────────────────────────────────────

class ContainerRuntime(ABC):
    """Minimal interface that PodmanClient satisfies."""

    @abstractmethod
    def container_create(
        self,
        name: str,
        image: str,
        env: dict,
        network: str,
        workspace_volume: str,
        home_volume: str,
        secrets: list[dict] | None = None,
        resource_limits: dict | None = None,
    ) -> dict: ...

    @abstractmethod
    def container_start(self, name: str) -> None: ...

    @abstractmethod
    def container_stop(self, name: str) -> None: ...

    @abstractmethod
    def container_remove(self, name: str) -> None: ...

    @abstractmethod
    def container_inspect(self, name: str) -> dict: ...

    @abstractmethod
    def container_exists(self, name: str) -> bool: ...

    @abstractmethod
    def container_is_running(self, name: str) -> bool: ...

    @abstractmethod
    def container_exec(self, name: str, cmd: list[str], env: dict | None = None) -> str: ...

    @abstractmethod
    def container_exec_checked(
        self, name: str, cmd: list[str], env: dict | None = None
    ) -> str: ...

    @abstractmethod
    def container_exec_stdin(
        self, container: str, cmd: list[str], stdin_data: bytes, *, timeout: float | None = None
    ) -> str:
        """Run a one-shot exec, write stdin_data to the process's stdin, wait for exit,
        and return stdout as a string."""
        ...

    @abstractmethod
    def container_archive_put(
        self,
        name: str,
        workspace_path: str,
        tar_body: bytes | Iterable[bytes],
        content_length: int | None = None,
    ) -> None: ...

    @abstractmethod
    def container_archive_get(self, name: str, workspace_path: str) -> httpx.Response: ...

    @abstractmethod
    def volume_create(self, name: str) -> None: ...

    @abstractmethod
    def volume_remove(self, name: str) -> None: ...

    @abstractmethod
    def secret_create(self, name: str, data: bytes) -> None: ...

    @abstractmethod
    def secret_remove(self, name: str) -> bool: ...

    @abstractmethod
    def worker_run(
        self,
        volume_name: str,
        cmd: list[str],
        timeout: float = 60.0,
        *,
        env: dict | None = None,
        writable: bool = False,
        tmpfs_size_bytes: int | None = None,
    ) -> bytes: ...

    @abstractmethod
    def volume_name_for_crew(self, crew_id: str) -> str: ...

    @abstractmethod
    def network_create(self, name: str) -> None: ...

    @abstractmethod
    def network_connect(self, container: str, network: str) -> None: ...

    @abstractmethod
    def network_disconnect(self, container: str, network: str) -> None: ...

    @abstractmethod
    def network_rm(self, name: str) -> None: ...

    @abstractmethod
    def container_networks(self, container: str) -> list[str]: ...

    @abstractmethod
    def system_info(self, *, timeout: float | None = None) -> dict: ...


# ── Podman client ─────────────────────────────────────────────────────────────

class PodmanClient(ContainerRuntime):
    """Minimal Podman REST client via Unix socket."""

    def __init__(self, sock_path: str) -> None:
        self._sock_path = sock_path
        transport = httpx.HTTPTransport(uds=sock_path)
        self._c = httpx.Client(
            transport=transport,
            base_url="http://d/v4.0.0",
            timeout=120.0,
        )

    def _req(self, method: str, path: str, **kw: Any) -> Any:
        timeout = bounded_timeout(kw.get("timeout"))
        if timeout is not None:
            kw["timeout"] = timeout
        r = self._c.request(method, path, **kw)
        r.raise_for_status()
        return r.json() if r.content else {}

    # ── containers ────────────────────────────────────────────────────────────

    def container_create(
        self,
        name: str,
        image: str,
        env: dict,
        network: str,
        workspace_volume: str,
        home_volume: str,
        secrets: list[dict] | None = None,
        resource_limits: dict | None = None,
    ) -> dict:
        spec: dict[str, Any] = {
            "name": name,
            "image": image,
            "env": env,
            "netns": {"nsmode": "bridge"},
            "Networks": {network: {}},
            "volumes": [
                {"name": workspace_volume,
                 "dest": KIRO_WORKSPACE_ROOT},
                {"name": home_volume, "dest": "/home/kirocrew"},
            ],
            # Prevent privilege escalation via setuid binaries and drop
            # the two highest-risk capabilities for crew containers.
            "no_new_privileges": True,
            "cap_drop": ["CAP_NET_RAW", "CAP_SYS_ADMIN"],
        }
        # Mount Podman secrets read-only into the container. Each entry
        # is {"source": <secret name>, "target": <abs path>, "uid", "gid",
        # "mode"} — Podman mounts it as a read-only bind mount that the container
        # cannot overwrite (CAP_SYS_ADMIN, needed to remount rw, is dropped
        # above). Used to deliver the Admiral Ed25519 public key immutably.
        #
        # A target must not sit under any dest in "volumes" above. Podman creates
        # the intermediate directories for a secret target as root:root, which
        # makes a volume-backed path unwritable to the container's own user.
        if secrets:
            spec["secrets"] = secrets
        if resource_limits:
            spec["resource_limits"] = resource_limits
        return self._req("POST", "/libpod/containers/create", json=spec)

    def container_start(self, name: str) -> None:
        r = self._c.post(f"/libpod/containers/{name}/start")
        if r.status_code not in (200, 204):
            r.raise_for_status()

    def container_stop(self, name: str) -> None:
        try:
            self._c.post(
                f"/libpod/containers/{name}/stop", params={"t": 10}
            ).raise_for_status()
        except httpx.HTTPStatusError as e:
            if e.response.status_code in (404,):
                return  # already gone — not an error
            logger.warning("container_stop %s failed: %s", name, e)
            raise

    def container_remove(self, name: str) -> None:
        try:
            self._c.delete(
                f"/libpod/containers/{name}", params={"force": "true"}
            ).raise_for_status()
        except httpx.HTTPStatusError as e:
            if e.response.status_code in (404,):
                return  # already gone — not an error
            logger.warning("container_remove %s failed: %s", name, e)
            raise

    def container_inspect(self, name: str) -> dict:
        """Inspect a container, returning the full JSON object."""
        timeout = bounded_timeout()
        options = {} if timeout is None else {"timeout": timeout}
        r = self._c.get(f"/libpod/containers/{name}/json", **options)
        r.raise_for_status()
        return r.json()

    def container_exists(self, name: str) -> bool:
        """Return True if the container exists, False on 404.

        Raises ``httpx.HTTPStatusError`` on any non-200/non-404 response so
        callers can distinguish a definitively-absent container from a
        transient Podman error.  Previously all non-200 responses returned
        False, conflating an I/O error with a genuine absence.
        """
        timeout = bounded_timeout()
        options = {} if timeout is None else {"timeout": timeout}
        r = self._c.get(f"/libpod/containers/{name}/json", **options)
        if r.status_code == 200:
            return True
        if r.status_code == 404:
            return False
        r.raise_for_status()  # non-200, non-404 → transient error, let caller decide
        return False  # unreachable; satisfies type checker

    def container_is_running(self, name: str) -> bool:
        """Return True if the container is running, False if stopped or absent (404).

        Raises ``httpx.HTTPStatusError`` on any other non-200 response so
        callers can distinguish a stopped/absent container from a transient
        Podman error.  Previously all non-200 responses returned False.
        """
        timeout = bounded_timeout()
        options = {} if timeout is None else {"timeout": timeout}
        r = self._c.get(f"/libpod/containers/{name}/json", **options)
        if r.status_code == 404:
            return False
        if r.status_code != 200:
            r.raise_for_status()  # transient error — let caller decide
        return r.json().get("State", {}).get("Status") == "running"

    def system_info(self, *, timeout: float | None = None) -> dict:
        """Query Podman system info (GET /libpod/info)."""
        options = {} if timeout is None else {"timeout": timeout}
        return self._req("GET", "/libpod/info", **options)

    def _demux(self, raw: bytes) -> str:
        """Demux Docker multiplexed stream format into plain text."""
        output = []
        i = 0
        while i + 8 <= len(raw):
            stream_type = raw[i]
            size = int.from_bytes(raw[i + 4:i + 8], "big")
            i += 8
            chunk = raw[i:i + size].decode("utf-8", errors="replace")
            if stream_type in (1, 2):
                output.append(chunk)
            i += size
        if not output and raw:
            return raw.decode("utf-8", errors="replace")
        return "".join(output)

    def container_exec(self, name: str, cmd: list[str], env: dict | None = None) -> str:
        """Run a command in a container, return combined stdout+stderr."""
        spec: dict = {
            "AttachStdout": True, "AttachStderr": True, "Cmd": cmd,
        }
        if env:
            spec["Env"] = [f"{k}={v}" for k, v in env.items()]
        r = self._req("POST", f"/libpod/containers/{name}/exec", json=spec)
        exec_id = r["Id"]
        req = self._c.build_request(
            "POST",
            f"/libpod/exec/{exec_id}/start",
            json={"Detach": False},
            headers={"Content-Type": "application/json"},
        )
        response = self._c.send(req)
        try:
            return self._demux(response.content)
        finally:
            response.close()

    # Timeout applied to the raw exec socket before the header-read loop.
    # Callers that immediately call sock.setblocking(False) after receiving the
    # socket override this timeout for their own reads; the constant therefore
    # only guards the header-read phase inside this method.
    PTY_SOCKET_TIMEOUT_SECS = 120.0
    # Monotonic deadline covering every blocking socket phase of a stdin exec:
    # connect, upgrade, stdin write, and output read.  A socket.timeout in any
    # phase closes the socket and reports an unknown command outcome.
    STDIN_EXEC_TIMEOUT_SECS = 120.0

    def container_exec_pty_stdin(
        self, name: str, cmd: list[str]
    ) -> "tuple[str, socket.socket, bytes]":
        """Start a PTY+stdin exec session via a raw Unix socket.

        Returns ``(exec_id, raw_socket, leftover_bytes)`` where *leftover_bytes*
        is any PTY output already received in the same read-chunk as the 101
        Switching Protocols headers.  Callers must pre-populate their read
        accumulator with these bytes so no output is lost.

        The socket is bidirectional: read from it to get PTY output, write to
        it to send stdin.  The caller is responsible for closing the socket when
        done.

        A timeout of ``PTY_SOCKET_TIMEOUT_SECS`` (120 s) is set on the socket
        before the header-read loop.  Callers calling ``setblocking(False)``
        after this method returns override that timeout for subsequent reads —
        the timeout therefore only guards the header-read phase performed here.

        kiro-cli ignores --identity-provider / --region flags when running
        interactively (upstream bug). This method provides a writable stdin so
        the caller can answer the interactive prompts programmatically.
        """
        spec: dict = {
            "AttachStdin": True,
            "AttachStdout": True,
            "AttachStderr": True,
            "Tty": True,
            "Cmd": cmd,
        }
        r = self._req("POST", f"/libpod/containers/{name}/exec", json=spec)
        exec_id = r["Id"]

        # Open a raw Unix socket — httpx can't do bidirectional hijacking.
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        success = False
        try:
            sock.connect(self._sock_path)
            # Set a timeout so a hung Podman socket cannot block a login thread
            # indefinitely.  Callers that call setblocking(False) immediately
            # after this method returns will override the timeout for their own
            # reads; the timeout therefore only guards the header-read loop below.
            sock.settimeout(self.PTY_SOCKET_TIMEOUT_SECS)

            body = json.dumps({"Detach": False}).encode()
            request_line = f"POST /v4.0.0/libpod/exec/{exec_id}/start HTTP/1.1\r\n"
            headers = (
                "Host: d\r\n"
                "Content-Type: application/json\r\n"
                f"Content-Length: {len(body)}\r\n"
                "Connection: Upgrade\r\n"
                "Upgrade: tcp\r\n"
                "\r\n"
            )
            sock.sendall((request_line + headers).encode() + body)

            # Read until end of HTTP response headers (the 101 Switching Protocols).
            response_buf = bytearray()
            while b"\r\n\r\n" not in response_buf:
                chunk = sock.recv(4096)
                if not chunk:
                    raise RuntimeError("Socket closed before exec upgrade completed")
                response_buf.extend(chunk)

            # Bytes after the header delimiter are PTY output that arrived in the
            # same read-chunk as the 101 headers.  Return them as leftover so the
            # caller can seed its accumulator and avoid losing early PTY output.
            delimiter_offset = response_buf.index(b"\r\n\r\n") + 4
            leftover = bytes(response_buf[delimiter_offset:])

            success = True
        finally:
            if not success:
                sock.close()

        return exec_id, sock, leftover

    @staticmethod
    def _check_response(response: Any, operation: str) -> None:
        if 200 <= response.status_code < 300:
            return
        try:
            detail = response.text.strip()
        except Exception:
            detail = ""
        if not detail:
            raw = getattr(response, "content", b"")
            if isinstance(raw, bytes):
                detail = raw.decode("utf-8", errors="replace").strip()
            else:
                detail = str(raw).strip()
        suffix = f": {detail}" if detail else ""
        raise RuntimeError(
            f"{operation} failed with HTTP {response.status_code}{suffix}"
        )

    def container_archive_put(
        self,
        name: str,
        workspace_path: str,
        tar_body: bytes | Iterable[bytes],
        content_length: int | None = None,
    ) -> None:
        """Copy a generated tar stream into a container workspace."""
        headers = {"Content-Type": "application/x-tar"}
        if isinstance(tar_body, bytes):
            content_length = len(tar_body)
        if content_length is not None:
            headers["Content-Length"] = str(content_length)
        response = self._c.request(
            "PUT",
            f"/libpod/containers/{name}/archive",
            params={"path": workspace_path, "pause": "false"},
            content=tar_body,
            headers=headers,
        )
        try:
            self._check_response(response, "Podman archive PUT")
        finally:
            response.close()

    def container_archive_get(
        self,
        name: str,
        workspace_path: str,
    ) -> httpx.Response:
        """Open a raw tar response for a file in a container workspace."""
        request = self._c.build_request(
            "GET",
            f"/libpod/containers/{name}/archive",
            params={"path": workspace_path},
        )
        response = self._c.send(request, stream=True)
        if 200 <= response.status_code < 300:
            return response

        try:
            raw = response.read()
        except Exception:
            raw = b""
        try:
            response.close()
        finally:
            detail = raw.decode("utf-8", errors="replace").strip()
        suffix = f": {detail}" if detail else ""
        if response.status_code == 404:
            raise ArchivePathNotFound(
                f"Podman archive GET failed with HTTP 404{suffix}"
            )
        raise RuntimeError(
            f"Podman archive GET failed with HTTP {response.status_code}{suffix}"
        )

    def container_exec_stdin(
        self,
        container: str,
        cmd: list[str],
        stdin_data: bytes,
        *,
        timeout: float | None = None,
    ) -> str:
        """Run a one-shot exec, write stdin_data to the process's stdin, wait for exit,
        and return stdout as a string.  Raises RuntimeError if the process exits non-zero
        or if any socket phase exceeds the operation deadline.

        Uses the Podman exec API with AttachStdin=True, then hijacks the connection
        via a raw Unix socket to write stdin_data before closing the write side.
        The response is demuxed using the existing _demux helper.  After the socket
        closes, the exec is inspected (GET /libpod/exec/{id}/json) to retrieve the
        exit code — identical to the pattern used by container_exec_checked.

        A monotonic deadline (``timeout``, default ``STDIN_EXEC_TIMEOUT_SECS``) bounds
        every blocking socket phase: connect, upgrade, stdin write, and output read.
        Any socket.timeout closes the socket and raises a sanitized RuntimeError that
        does not expose stdin_data content.  A timed-out command reports an unknown
        outcome; callers must not replay it automatically.
        """
        if timeout is None:
            timeout = self.STDIN_EXEC_TIMEOUT_SECS

        spec: dict = {
            "AttachStdin": True,
            "AttachStdout": True,
            "AttachStderr": True,
            "Tty": False,
            "Cmd": cmd,
        }
        r = self._req("POST", f"/libpod/containers/{container}/exec", json=spec)
        exec_id = r["Id"]

        deadline = time.monotonic() + bounded_timeout(timeout)
        # One socket ownership scope: the single finally below closes the socket on
        # every exit path — success, non-zero exit, or timeout.
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            # ── connect ───────────────────────────────────────────────────────
            _left = deadline - time.monotonic()
            if _left <= 0:
                raise RuntimeError(
                    "stdin exec deadline reached before connect: unknown outcome, do not retry"
                )
            sock.settimeout(_left)
            try:
                sock.connect(self._sock_path)
            except socket.timeout:
                raise RuntimeError(
                    "stdin exec timed out in 'connect': unknown outcome, do not retry"
                )

            # ── send upgrade request ──────────────────────────────────────────
            body = json.dumps({"Detach": False}).encode()
            request_line = f"POST /v4.0.0/libpod/exec/{exec_id}/start HTTP/1.1\r\n"
            headers = (
                "Host: d\r\n"
                "Content-Type: application/json\r\n"
                f"Content-Length: {len(body)}\r\n"
                "Connection: Upgrade\r\n"
                "Upgrade: tcp\r\n"
                "\r\n"
            )
            _left = deadline - time.monotonic()
            if _left <= 0:
                raise RuntimeError(
                    "stdin exec deadline reached before upgrade: unknown outcome, do not retry"
                )
            sock.settimeout(_left)
            try:
                sock.sendall((request_line + headers).encode() + body)
            except socket.timeout:
                raise RuntimeError(
                    "stdin exec timed out in 'upgrade': unknown outcome, do not retry"
                )

            # ── read 101 upgrade headers ──────────────────────────────────────
            response_buf = bytearray()
            while b"\r\n\r\n" not in response_buf:
                _left = deadline - time.monotonic()
                if _left <= 0:
                    raise RuntimeError(
                        "stdin exec deadline reached during upgrade read: unknown outcome, do not retry"
                    )
                sock.settimeout(_left)
                try:
                    chunk = sock.recv(4096)
                except socket.timeout:
                    raise RuntimeError(
                        "stdin exec timed out in 'upgrade read': unknown outcome, do not retry"
                    )
                if not chunk:
                    raise RuntimeError("Socket closed before exec upgrade completed")
                response_buf.extend(chunk)

            # ── write stdin ───────────────────────────────────────────────────
            # socket.timeout is a subclass of OSError; catching it explicitly
            # here surfaces the timeout before the generic OSError handler below
            # can swallow it.
            _left = deadline - time.monotonic()
            if _left <= 0:
                raise RuntimeError(
                    "stdin exec deadline reached before stdin write: unknown outcome, do not retry"
                )
            sock.settimeout(_left)
            try:
                sock.sendall(stdin_data)
                sock.shutdown(socket.SHUT_WR)
            except socket.timeout:
                raise RuntimeError(
                    "stdin exec timed out in 'stdin write': unknown outcome, do not retry"
                ) from None
            except OSError:
                pass

            # ── read output ───────────────────────────────────────────────────
            output_buf = bytearray()
            while True:
                _left = deadline - time.monotonic()
                if _left <= 0:
                    raise RuntimeError(
                        "stdin exec deadline reached during output read: unknown outcome, do not retry"
                    )
                sock.settimeout(_left)
                try:
                    chunk = sock.recv(65536)
                except socket.timeout:
                    raise RuntimeError(
                        "stdin exec timed out in 'output read': unknown outcome, do not retry"
                    )
                if not chunk:
                    break
                output_buf.extend(chunk)
        finally:
            sock.close()

        output = self._demux(bytes(output_buf))

        # Inspect the exec to get the exit code — same pattern as container_exec_checked.
        timeout = bounded_timeout()
        timeout_options = {} if timeout is None else {"timeout": timeout}
        inspected = self._c.get(f"/libpod/exec/{exec_id}/json", **timeout_options)
        try:
            self._check_response(inspected, "Podman exec inspect")
            exit_code = inspected.json().get("ExitCode")
        finally:
            inspected.close()

        if exit_code is None:
            raise RuntimeError(
                f"Podman exec {exec_id} returned no exit code: {output.strip()}"
            )
        if exit_code != 0:
            detail = output.strip() or "(no output)"
            raise RuntimeError(
                f"Podman exec {exec_id} exited with code {exit_code}: {detail}"
            )
        return output

    def container_exec_checked(
        self,
        name: str,
        cmd: list[str],
        env: dict | None = None,
    ) -> str:
        """Run a no-stdin command and fail when its process exits non-zero."""
        spec: dict = {
            "AttachStdout": True,
            "AttachStderr": True,
            "Cmd": cmd,
        }
        if env:
            spec["Env"] = [f"{k}={v}" for k, v in env.items()]

        created = self._req(
            "POST", f"/libpod/containers/{name}/exec", json=spec
        )
        exec_id = created["Id"]
        timeout = bounded_timeout()
        timeout_options = {} if timeout is None else {"timeout": timeout}
        started = self._c.post(
            f"/libpod/exec/{exec_id}/start",
            json={"Detach": False},
            headers={"Content-Type": "application/json"},
            **timeout_options,
        )
        try:
            self._check_response(started, "Podman exec start")
            output = self._demux(started.content)
        finally:
            started.close()

        timeout = bounded_timeout()
        timeout_options = {} if timeout is None else {"timeout": timeout}
        inspected = self._c.get(f"/libpod/exec/{exec_id}/json", **timeout_options)
        try:
            self._check_response(inspected, "Podman exec inspect")
            exit_code = inspected.json().get("ExitCode")
        finally:
            inspected.close()

        if exit_code is None:
            raise RuntimeError(
                f"Podman exec {exec_id} returned no exit code: {output.strip()}"
            )
        if exit_code != 0:
            detail = output.strip() or "(no output)"
            raise RuntimeError(
                f"Podman exec {exec_id} exited with code {exit_code}: {detail}"
            )
        return output

    # ── volumes ───────────────────────────────────────────────────────────────

    def volume_create(self, name: str) -> None:
        try:
            self._req("POST", "/libpod/volumes/create", json={"Name": name})
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 409:
                return  # volume already exists — idempotent
            logger.warning("volume_create %s failed: %s", name, e)
            raise

    def volume_remove(self, name: str) -> None:
        try:
            self._c.delete(
                f"/libpod/volumes/{name}", params={"force": "true"}
            ).raise_for_status()
        except httpx.HTTPStatusError as e:
            if e.response.status_code in (404,):
                return  # already gone — not an error
            logger.warning("volume_remove %s failed: %s", name, e)
            raise

    # ── secrets ────────────────────────────────────────────────────────────────

    def secret_create(self, name: str, data: bytes) -> None:
        """Create a Podman secret named ``name`` holding raw ``data`` bytes.

        POSTs the raw bytes to ``/libpod/secrets/create?name=<name>``. Podman
        secrets live in a global namespace (not scoped to a container), so the
        name must be unique per crew. Raises on any HTTP error other than a
        pre-existing secret (409), which is treated as idempotent success — a
        leftover secret from a prior launch of the same crew_id is overwritten
        by removing then recreating in the caller when needed; here we surface
        real failures so a launch does not proceed with a stale secret.
        """
        r = self._c.post(
            "/libpod/secrets/create",
            params={"name": name},
            content=data,
            headers={"Content-Type": "application/octet-stream"},
        )
        if r.status_code in (200, 201):
            return
        # 409 = a secret with this name already exists. Remove and retry once so
        # the crew always gets the freshly-generated public key, never a stale
        # one left behind by a failed prior launch of the same crew_id.
        if r.status_code == 409:
            self.secret_remove(name)
            r2 = self._c.post(
                "/libpod/secrets/create",
                params={"name": name},
                content=data,
                headers={"Content-Type": "application/octet-stream"},
            )
            r2.raise_for_status()
            return
        r.raise_for_status()

    def secret_remove(self, name: str) -> bool:
        """Remove the Podman secret named ``name`` (best-effort, idempotent)."""
        try:
            self._c.delete(f"/libpod/secrets/{name}").raise_for_status()
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return True
            logger.warning("secret_remove %s failed: %s", name, exc)
            return False
        except Exception as exc:
            logger.warning("secret_remove %s failed: %s", name, exc)
            return False
        return True

    # ── worker sidecar ────────────────────────────────────────────────────────

    @staticmethod
    def volume_name_for_crew(crew_id: str) -> str:
        """Return the workspace volume name for a crew (``gs-vol-{crew_id}``)."""
        return f"{CREW_VOLUME_PREFIX}{crew_id}"

    def _image_exists(self, image: str) -> bool:
        r = self._c.get(f"/libpod/images/{image}/exists")
        return r.status_code == 204

    def worker_run(
        self,
        volume_name: str,
        cmd: list[str],
        timeout: float = 60.0,
        *,
        env: dict | None = None,
        writable: bool = False,
        tmpfs_size_bytes: int | None = None,
    ) -> bytes:
        """Run one command in a disposable worker container and return stdout.

        Spins up ``localhost/gs-worker:latest`` with ``volume_name`` mounted
        at ``/workspace``, runs ``cmd``, waits for exit, and always removes
        the container. The default mount is read-only; writable commands can
        request the crew's uid and a per-operation bounded tmpfs. Equivalent
        to::

            podman run --rm -v {volume_name}:/workspace:ro \
                localhost/gs-worker:latest {cmd}

        Returns the raw stdout bytes on success. Raises:
          * ``WorkerImageMissing`` if the worker image is not present;
          * ``WorkerCommandError`` (with exit code + combined output) if the
            command exits non-zero;
          * ``RuntimeError`` for any other Podman/infra failure.

        The container joins no network. Writable mode runs as uid/gid 1000,
        matching the crew workspace owner. A requested tmpfs is size-capped by
        Podman and is isolated to this disposable operation.
        """
        if not self._image_exists(WORKER_IMAGE):
            raise WorkerImageMissing(
                f"Worker image {WORKER_IMAGE} is not present. "
                "Run install.sh to build it."
            )

        name = f"gs-worker-{secrets.token_hex(8)}"
        volume = {"name": volume_name, "dest": WORKER_MOUNT}
        if not writable:
            volume["options"] = ["ro"]
        spec = {
            "name": name,
            "image": WORKER_IMAGE,
            "command": cmd,
            "netns": {"nsmode": "none"},
            "volumes": [volume],
            # Prevent privilege escalation and drop high-risk capabilities.
            "no_new_privileges": True,
            "cap_drop": ["CAP_NET_RAW", "CAP_SYS_ADMIN"],
        }
        if writable:
            spec["user"] = "1000:1000"
        if env:
            spec["env"] = env
        if tmpfs_size_bytes is not None:
            page_size = int(os.sysconf("SC_PAGE_SIZE"))
            if tmpfs_size_bytes <= 0:
                raise ValueError("tmpfs size must be positive")
            bounded_size = tmpfs_size_bytes // page_size * page_size
            if bounded_size <= 0:
                raise ValueError(f"tmpfs size must be at least {page_size} bytes")
            spec["mounts"] = [{
                "type": "tmpfs",
                "source": "tmpfs",
                "destination": BUNDLE_STORAGE_ROOT,
                "options": [
                    "rw", "nosuid", "nodev", "noexec", "mode=1777",
                    f"size={bounded_size}",
                ],
            }]

        created = False
        try:
            self._req("POST", "/libpod/containers/create", json=spec)
            created = True
            self.container_start(name)

            # Block until the container exits, capturing its exit code.
            wait = self._c.post(
                f"/libpod/containers/{name}/wait",
                params={"condition": "exited"},
                timeout=timeout,
            )
            wait.raise_for_status()
            try:
                exit_code = int(wait.json())
            except (ValueError, TypeError):
                # Podman may return {"StatusCode": N, "Error": {...}} instead of
                # a bare integer (older API versions / edge cases). Guard against
                # None or other non-dict responses so .get() doesn't AttributeError.
                body = wait.json() if wait.content else None
                if isinstance(body, dict):
                    exit_code = int(body.get("StatusCode", 1))
                else:
                    exit_code = 1

            # Fetch stdout+stderr from the logs endpoint (demuxed).
            logs = self._c.get(
                f"/libpod/containers/{name}/logs",
                params={"stdout": "true", "stderr": "true"},
            )
            raw = logs.content if logs.status_code == 200 else b""
            output = self._demux(raw)

            if exit_code != 0:
                raise WorkerCommandError(exit_code, output)
            # stdout only: re-demux keeping just stream type 1 would drop stderr,
            # but for the success path callers want the command's stdout bytes.
            return self._demux_stdout(raw)
        except (WorkerCommandError, WorkerImageMissing):
            raise
        except httpx.HTTPStatusError as e:
            raise RuntimeError(f"Worker container failed: {e}") from e
        finally:
            # Keep the worker until its exit code and logs have been collected.
            if created:
                try:
                    self._c.delete(
                        f"/libpod/containers/{name}", params={"force": "true"}
                    ).raise_for_status()
                except httpx.HTTPStatusError as e:
                    if e.response.status_code not in (404,):
                        logger.warning("worker cleanup failed to remove %s: %s", name, e)
                except Exception as e:
                    logger.warning("worker cleanup failed to remove %s: %s", name, e)

    def _demux_stdout(self, raw: bytes) -> bytes:
        """Demux a Docker multiplexed stream, keeping only stdout (type 1) bytes.

        Unlike ``_demux`` (which returns combined stdout+stderr as text), this
        returns raw stdout bytes so binary payloads (git bundles) survive.
        """
        out = bytearray()
        i = 0
        matched = False
        while i + 8 <= len(raw):
            stream_type = raw[i]
            size = int.from_bytes(raw[i + 4:i + 8], "big")
            i += 8
            chunk = raw[i:i + size]
            if stream_type == 1:
                out.extend(chunk)
                matched = True
            i += size
        if not matched and raw:
            # Stream was not multiplexed (no TTY framing) — return as-is.
            return raw
        return bytes(out)

    # ── networks ──────────────────────────────────────────────────────────────

    def network_create(self, name: str) -> None:
        try:
            self._req("POST", "/libpod/networks/create",
                      json={"name": name, "dns_enabled": True})
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 409:
                return  # network already exists — idempotent
            logger.warning("network_create %s failed: %s", name, e)
            raise

    def network_connect(self, container: str, network: str) -> None:
        """Connect a container to a network (idempotent — ignores 'already connected' errors).

        Wraps ``POST /libpod/networks/{network}/connect``.
        Raises on non-409 HTTP errors or connection failures so callers can
        detect and log failures rather than silently continuing with a broken
        network state.
        """
        r = self._c.post(
            f"/libpod/networks/{network}/connect",
            json={"Container": container},
        )
        if r.status_code not in (200, 204):
            # 409 means already connected — treat as success (idempotent).
            if r.status_code != 409:
                r.raise_for_status()

    def network_disconnect(self, container: str, network: str) -> None:
        """Disconnect a container from a network (best-effort).

        Wraps ``POST /libpod/networks/{network}/disconnect``.
        """
        try:
            r = self._c.post(
                f"/libpod/networks/{network}/disconnect",
                json={"Container": container, "Force": True},
            )
            if r.status_code not in (200, 204):
                r.raise_for_status()
        except httpx.HTTPStatusError as e:
            if e.response.status_code in (404,):
                return  # container or network already gone — not an error
            logger.warning("network_disconnect %s/%s failed: %s", container, network, e)
            raise

    def network_rm(self, name: str) -> None:
        """Remove a network (best-effort)."""
        try:
            r = self._c.delete(f"/libpod/networks/{name}")
            if r.status_code not in (200, 204):
                r.raise_for_status()
        except httpx.HTTPStatusError as e:
            if e.response.status_code in (404,):
                return  # already gone — not an error
            logger.warning("network_rm %s failed: %s", name, e)
            raise

    def container_networks(self, container: str) -> list[str]:
        """Return the list of network names the container is currently connected to.

        Parses ``NetworkSettings.Networks`` from ``container_inspect``.
        Returns an empty list if the container does not exist or has no network info.
        """
        try:
            info = self.container_inspect(container)
            networks = info.get("NetworkSettings", {}).get("Networks", {})
            return list(networks.keys())
        except Exception:
            return []


# ── Singleton ─────────────────────────────────────────────────────────────────

_podman: PodmanClient | None = None


def _get_podman() -> PodmanClient:
    global _podman
    if _podman is None:
        if not Path(PODMAN_SOCK).exists():
            raise RuntimeError(
                f"Podman socket not found at {PODMAN_SOCK}. "
                "Mount: -v /run/user/1000/podman/podman.sock:"
                "/run/user/1000/podman/podman.sock"
            )
        _podman = PodmanClient(PODMAN_SOCK)
    return _podman


# ── Memory helpers ────────────────────────────────────────────────────────────

class MemoryInfoUnavailable(RuntimeError):
    """Raised when available host memory cannot be determined."""


def _parse_linux_mem_available_gb(meminfo: str) -> float:
    """Parse Linux MemAvailable from /proc/meminfo and return GiB."""
    for line in meminfo.splitlines():
        key, separator, value = line.partition(":")
        if key != "MemAvailable":
            continue
        fields = value.split()
        if separator and len(fields) == 2 and fields[1] == "kB":
            try:
                available_kib = int(fields[0])
            except ValueError as exc:
                raise MemoryInfoUnavailable(
                    "Invalid MemAvailable value in /proc/meminfo"
                ) from exc
            if available_kib >= 0:
                return round(available_kib / (1024 ** 2), 1)
        raise MemoryInfoUnavailable("Invalid MemAvailable value in /proc/meminfo")
    raise MemoryInfoUnavailable("MemAvailable not found in /proc/meminfo")


def _get_host_memory_gb(podman: PodmanClient) -> float:
    """Extract available memory (GiB) from the host.

    On Linux, read the kernel's MemAvailable estimate directly because
    Podman's remote info API may expose only raw memFree. On non-Linux hosts,
    use Podman system info, preferring memAvailable when available.
    """
    if sys.platform.startswith("linux"):
        try:
            meminfo = Path("/proc/meminfo").read_text(encoding="ascii")
        except OSError as exc:
            raise MemoryInfoUnavailable(f"Could not read /proc/meminfo: {exc}") from exc
        return _parse_linux_mem_available_gb(meminfo)

    info = podman.system_info()
    host = info.get("host", {})
    mem_bytes = host.get("memAvailable", host.get("memFree", 0))
    return round(mem_bytes / (1024 ** 3), 1)


_host_memory_cache: tuple[float, float] | None = None
_host_memory_cache_lock = threading.Lock()


def _get_host_memory_gb_cached(podman: PodmanClient) -> float | None:
    """Return available memory with 5-second TTL cache.

    Returns None if the platform's memory source is unavailable. Thread-safe
    via _host_memory_cache_lock.
    """
    global _host_memory_cache
    now = time.monotonic()
    with _host_memory_cache_lock:
        if _host_memory_cache is not None:
            ts, value = _host_memory_cache
            if now - ts < 5.0:
                return value
    try:
        value = _get_host_memory_gb(podman)
        with _host_memory_cache_lock:
            _host_memory_cache = (now, value)
        return value
    except Exception:
        return None


_podman_disk_cache: tuple[PodmanClient, float, int | None] | None = None
_podman_disk_lock = threading.Lock()


def _get_podman_disk_available_bytes(podman: PodmanClient | None) -> int | None:
    """Return graph root headroom from the configured Podman server itself."""
    global _podman_disk_cache
    if podman is None:
        return None
    if not _podman_disk_lock.acquire(timeout=0.05):
        return None
    try:
        cached = _podman_disk_cache
        if cached and cached[0] is podman and time.monotonic() - cached[1] < 5:
            return cached[2]
        value = None
        try:
            store = podman.system_info(timeout=1).get("store", {})
            allocated, used = store.get("graphRootAllocated"), store.get("graphRootUsed")
            if type(allocated) is int and type(used) is int and 0 <= used <= allocated:
                value = allocated - used
        except Exception:
            pass
        _podman_disk_cache = (podman, time.monotonic(), value)
        return value
    finally:
        _podman_disk_lock.release()


def _wait_for_memory(podman: PodmanClient, required_gb: float, timeout_secs: int) -> float:
    """Block until host has required_gb free, or timeout_secs expires.

    Returns current free GB (may be < required_gb on timeout).
    """
    deadline = time.monotonic() + timeout_secs
    while True:
        free_gb = _get_host_memory_gb(podman)
        if free_gb >= required_gb:
            return free_gb
        if time.monotonic() >= deadline:
            return free_gb
        time.sleep(5)
