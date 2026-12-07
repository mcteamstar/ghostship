"""Unit tests for transport/podman.py — PodmanClient and FakePodmanClient (TRN-284).

Covers:
- container_create: success (201) and error (500) paths
- container_exec_stdin: success and non-zero exit code
- container_archive_put / container_archive_get: success
- network_create / network_connect / network_disconnect: success
- volume_create / volume_remove: success
- Socket failure (connection refused) raises structured exception
- FakePodmanClient interface parity: every public method on PodmanClient exists
  on FakePodmanClient with a compatible signature
"""

from __future__ import annotations

import inspect
import unittest
from unittest.mock import MagicMock, patch

import httpx2 as httpx


def _response(status_code: int, content: bytes = b"", json_data=None) -> httpx.Response:
    """Build a real response with its request attached for raise_for_status()."""
    request = httpx.Request("GET", "http://podman.test/v4.0.0")
    if json_data is not None and not content:
        return httpx.Response(status_code, request=request, json=json_data)
    return httpx.Response(status_code, request=request, content=content)


def _status_error(status_code: int, content: bytes = b"") -> httpx.HTTPStatusError:
    response = _response(status_code, content)
    return httpx.HTTPStatusError(
        f"HTTP {status_code}", request=response.request, response=response,
    )


# ── TestContainerCreate ───────────────────────────────────────────────────────

class TestContainerCreate(unittest.TestCase):
    """container_create: success (201/200) and error (500) paths."""

    def _make_client(self, mock_client):
        """Build a PodmanClient using mock_client as the inner HTTP client."""
        try:
            from podman import PodmanClient  # container flat /app/
        except ModuleNotFoundError:
            from transport.podman import PodmanClient  # local dev
        pc = PodmanClient.__new__(PodmanClient)
        pc._sock_path = "/fake.sock"
        pc._c = mock_client
        return pc

    def test_container_create_success(self):
        """Successful create returns a dict with the container Id."""
        mock_client = MagicMock()
        mock_resp = _response(201, b'{"Id": "abc123"}', {"Id": "abc123"})
        mock_client.request.return_value = mock_resp
        pc = self._make_client(mock_client)
        result = pc.container_create(
            name="gs-test",
            image="localhost/kirocrew:latest",
            env={"KEY": "val"},
            network="ghost-network",
            workspace_volume="gs-vol-test",
            home_volume="gs-home-test",
        )
        self.assertEqual(result.get("Id"), "abc123")
        mock_client.request.assert_called_once()
        call_kwargs = mock_client.request.call_args
        self.assertEqual(call_kwargs[0][0], "POST")
        self.assertNotIn("resource_limits", call_kwargs.kwargs["json"])

    def test_container_create_passes_opt_in_oci_limits(self):
        mock_client = MagicMock()
        mock_client.request.return_value = _response(201, b'{"Id": "abc123"}')
        pc = self._make_client(mock_client)
        limits = {"cpu": {"quota": 50000, "period": 100000},
                  "memory": {"limit": 134217728}, "pids": {"limit": 32}}
        pc.container_create("gs-test", "localhost/spec-ops:latest", {}, "net",
                            "work", "home", resource_limits=limits)
        self.assertEqual(mock_client.request.call_args.kwargs["json"]["resource_limits"], limits)

    def test_container_create_error_raises(self):
        """A 500 response from container_create raises HTTPStatusError."""
        mock_client = MagicMock()
        err_resp = _response(500, b"internal error")
        mock_client.request.return_value = err_resp
        pc = self._make_client(mock_client)
        with self.assertRaises(httpx.HTTPStatusError):
            pc.container_create(
                name="gs-bad",
                image="bad-image",
                env={},
                network="net",
                workspace_volume="vol",
                home_volume="hvol",
            )


# ── TestContainerExecStdin ────────────────────────────────────────────────────

class TestContainerExecStdin(unittest.TestCase):
    """container_exec_stdin: success and non-zero exit code raise RuntimeError."""

    def _make_client_with_socket(self, sock_path="/fake.sock"):
        """Build a PodmanClient stub where the socket interaction is mocked."""
        try:
            from podman import PodmanClient  # container flat /app/
        except ModuleNotFoundError:
            from transport.podman import PodmanClient  # local dev
        pc = PodmanClient.__new__(PodmanClient)
        pc._sock_path = sock_path
        pc._c = MagicMock()
        return pc

    def test_exec_stdin_success(self):
        """exec_stdin: returns stdout when exit code is 0."""
        pc = self._make_client_with_socket()

        # Stub _req (POST .../exec) → returns exec id
        pc._req = MagicMock(return_value={"Id": "exec-001"})

        # Build a fake socket that produces 101 upgrade headers + payload, then EOF.
        header = b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: tcp\r\n\r\n"
        # Multiplexed stdout frame: type=1, reserved 3 bytes, 4-byte big-endian size=5, data=b"hello"
        import struct
        frame = b"\x01\x00\x00\x00" + struct.pack(">I", 5) + b"hello"

        # Provide both the 101 header chunk (with empty remainder) and a frame chunk, then EOF
        call_count = [0]

        def fake_recv(size):
            call_count[0] += 1
            if call_count[0] == 1:
                return header
            elif call_count[0] == 2:
                return frame
            else:
                return b""  # EOF

        fake_sock = MagicMock()
        fake_sock.recv = MagicMock(side_effect=fake_recv)
        fake_sock.sendall = MagicMock()
        fake_sock.connect = MagicMock()
        fake_sock.shutdown = MagicMock()
        fake_sock.close = MagicMock()
        fake_sock.__enter__ = MagicMock(return_value=fake_sock)
        fake_sock.__exit__ = MagicMock(return_value=False)

        # Stub exec inspect: ExitCode=0
        inspect_resp = _response(200, b'{"ExitCode": 0}', {"ExitCode": 0})
        pc._c.get.return_value = inspect_resp

        with patch("socket.socket", return_value=fake_sock):
            result = pc.container_exec_stdin(
                container="gs-test",
                cmd=["cat"],
                stdin_data=b"data",
            )
        self.assertIn("hello", result)
        # 1.2: stdin delivery — sendall must have been called with the stdin bytes.
        sendall_args = [c[0][0] for c in fake_sock.sendall.call_args_list]
        self.assertIn(b"data", sendall_args, "stdin_data was not delivered via sendall")
        # 1.2: cleanup — socket must be closed on successful completion.
        fake_sock.close.assert_called()

    def test_exec_stdin_nonzero_exit_raises(self):
        """exec_stdin: non-zero exit code raises RuntimeError."""
        pc = self._make_client_with_socket()
        pc._req = MagicMock(return_value={"Id": "exec-002"})

        header = b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: tcp\r\n\r\n"

        call_count = [0]

        def fake_recv(size):
            call_count[0] += 1
            if call_count[0] == 1:
                return header
            else:
                return b""  # EOF immediately after headers

        fake_sock = MagicMock()
        fake_sock.recv = MagicMock(side_effect=fake_recv)
        fake_sock.sendall = MagicMock()
        fake_sock.connect = MagicMock()
        fake_sock.shutdown = MagicMock()
        fake_sock.close = MagicMock()

        inspect_resp = _response(200, b'{"ExitCode": 1}', {"ExitCode": 1})
        pc._c.get.return_value = inspect_resp

        with patch("socket.socket", return_value=fake_sock):
            with self.assertRaises(RuntimeError) as ctx:
                pc.container_exec_stdin(
                    container="gs-test",
                    cmd=["false"],
                    stdin_data=b"",
                )
        self.assertIn("1", str(ctx.exception))
        # 1.2: cleanup — socket must be closed even after a non-zero exit.
        fake_sock.close.assert_called()


# ── TestExecStdinDeadline ─────────────────────────────────────────────────────

class TestExecStdinDeadline(unittest.TestCase):
    """container_exec_stdin: bounded deadline, cleanup, and sanitized error messages.

    Covers TRN-390 task 1.1: stalls during connect, upgrade read, stdin write,
    and output read must close the socket and report a sanitized timeout without
    exposing stdin_data content.  A write timeout must surface before the
    existing generic OSError handler can swallow it.
    """

    def _make_client(self):
        try:
            from podman import PodmanClient
        except ModuleNotFoundError:
            from transport.podman import PodmanClient
        pc = PodmanClient.__new__(PodmanClient)
        pc._sock_path = "/fake.sock"
        pc._c = MagicMock()
        return pc

    def _header_sock(self):
        """Return a fake socket that delivers a complete 101 header on the first recv,
        then raises socket.timeout on the first output read (simulates output stall)."""
        import socket as _socket
        header = b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: tcp\r\n\r\n"
        recv_calls = [0]

        def fake_recv(size):
            recv_calls[0] += 1
            if recv_calls[0] == 1:
                return header
            raise _socket.timeout("timed out")

        fake_sock = MagicMock()
        fake_sock.recv = MagicMock(side_effect=fake_recv)
        fake_sock.sendall = MagicMock()
        fake_sock.connect = MagicMock()
        fake_sock.settimeout = MagicMock()
        fake_sock.shutdown = MagicMock()
        fake_sock.close = MagicMock()
        return fake_sock

    # ── connect stall ─────────────────────────────────────────────────────────

    def test_connect_stall_reports_timeout_and_closes_socket(self):
        """A socket.timeout during connect raises a sanitized RuntimeError and closes the socket."""
        import socket as _socket
        pc = self._make_client()
        pc._req = MagicMock(return_value={"Id": "exec-stall-connect"})

        fake_sock = MagicMock()
        fake_sock.connect = MagicMock(side_effect=_socket.timeout("timed out on connect"))
        fake_sock.settimeout = MagicMock()
        fake_sock.close = MagicMock()

        with patch("socket.socket", return_value=fake_sock):
            with self.assertRaises(RuntimeError) as ctx:
                pc.container_exec_stdin(
                    container="gs-test",
                    cmd=["cat"],
                    stdin_data=b"secret data must not appear",
                )
        self.assertIn("timed out", str(ctx.exception).lower())
        # Sanitized: stdin content must not appear in the error message.
        self.assertNotIn("secret data must not appear", str(ctx.exception))
        # Socket must be closed even when connect itself fails.
        fake_sock.close.assert_called()

    # ── upgrade read stall ────────────────────────────────────────────────────

    def test_upgrade_read_stall_reports_timeout_and_closes_socket(self):
        """A stall during upgrade header read raises a timeout error and closes the socket."""
        import socket as _socket
        pc = self._make_client()
        pc._req = MagicMock(return_value={"Id": "exec-stall-upgrade"})

        header_partial = b"HTTP/1.1 101 Switching"  # no \r\n\r\n yet
        recv_calls = [0]

        def fake_recv(size):
            recv_calls[0] += 1
            if recv_calls[0] == 1:
                return header_partial
            raise _socket.timeout("timed out")

        fake_sock = MagicMock()
        fake_sock.recv = MagicMock(side_effect=fake_recv)
        fake_sock.sendall = MagicMock()
        fake_sock.connect = MagicMock()
        fake_sock.settimeout = MagicMock()
        fake_sock.shutdown = MagicMock()
        fake_sock.close = MagicMock()

        with patch("socket.socket", return_value=fake_sock):
            with self.assertRaises(RuntimeError) as ctx:
                pc.container_exec_stdin(
                    container="gs-test",
                    cmd=["cat"],
                    stdin_data=b"secret input that must not appear",
                )
        # Must mention timeout in the error.
        self.assertIn("timed out", str(ctx.exception).lower())
        # Must NOT contain stdin data in the error message.
        self.assertNotIn("secret input that must not appear", str(ctx.exception))
        # Socket must be closed.
        fake_sock.close.assert_called()

    # ── stdin write timeout surfaces before OSError handler ───────────────────

    def test_stdin_write_timeout_bypasses_generic_oserror_handler(self):
        """A socket.timeout during stdin write raises RuntimeError (not silently swallowed).

        socket.timeout is a subclass of OSError; a plain 'except OSError: pass'
        would swallow it.  The new code catches socket.timeout before the generic
        handler so the caller always sees the timeout.
        """
        import socket as _socket
        pc = self._make_client()
        pc._req = MagicMock(return_value={"Id": "exec-stall-write"})

        header = b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: tcp\r\n\r\n"
        recv_calls = [0]

        def fake_recv(size):
            recv_calls[0] += 1
            if recv_calls[0] == 1:
                return header
            return b""

        # sendall: first call sends the upgrade request (ok), second sends stdin (timeout).
        sendall_calls = [0]

        def fake_sendall(data):
            sendall_calls[0] += 1
            if sendall_calls[0] == 2:
                raise _socket.timeout("timed out on stdin write")

        fake_sock = MagicMock()
        fake_sock.recv = MagicMock(side_effect=fake_recv)
        fake_sock.sendall = MagicMock(side_effect=fake_sendall)
        fake_sock.connect = MagicMock()
        fake_sock.settimeout = MagicMock()
        fake_sock.shutdown = MagicMock()
        fake_sock.close = MagicMock()

        with patch("socket.socket", return_value=fake_sock):
            with self.assertRaises(RuntimeError) as ctx:
                pc.container_exec_stdin(
                    container="gs-test",
                    cmd=["cat"],
                    stdin_data=b"classified stdin",
                )
        self.assertIn("timed out", str(ctx.exception).lower())
        # Sanitized: stdin content must not appear in the error message.
        self.assertNotIn("classified stdin", str(ctx.exception))
        fake_sock.close.assert_called()

    # ── output read stall ─────────────────────────────────────────────────────

    def test_output_read_stall_reports_timeout_and_closes_socket(self):
        """A stall during output read raises a timeout error and closes the socket."""
        import socket as _socket
        pc = self._make_client()
        pc._req = MagicMock(return_value={"Id": "exec-stall-out"})

        fake_sock = self._header_sock()  # times out on second recv (first output read)

        with patch("socket.socket", return_value=fake_sock):
            with self.assertRaises(RuntimeError) as ctx:
                pc.container_exec_stdin(
                    container="gs-test",
                    cmd=["cat"],
                    stdin_data=b"",
                )
        self.assertIn("timed out", str(ctx.exception).lower())
        fake_sock.close.assert_called()

    # ── settimeout called before every blocking phase ─────────────────────────

    def test_settimeout_called_before_each_phase(self):
        """settimeout is invoked at least once per blocking phase: connect, upgrade
        send, header recv loop, stdin write, and output recv loop."""
        import struct
        pc = self._make_client()
        pc._req = MagicMock(return_value={"Id": "exec-timeout-phases"})

        header = b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: tcp\r\n\r\n"
        frame = b"\x01\x00\x00\x00" + struct.pack(">I", 5) + b"hello"
        recv_calls = [0]

        def fake_recv(size):
            recv_calls[0] += 1
            if recv_calls[0] == 1:
                return header
            elif recv_calls[0] == 2:
                return frame
            return b""

        fake_sock = MagicMock()
        fake_sock.recv = MagicMock(side_effect=fake_recv)
        fake_sock.settimeout = MagicMock()

        inspect_resp = _response(200, b'{"ExitCode": 0}', {"ExitCode": 0})
        pc._c.get.return_value = inspect_resp

        with patch("socket.socket", return_value=fake_sock):
            pc.container_exec_stdin(container="gs-test", cmd=["cat"], stdin_data=b"x")

        # Expect at least 5 settimeout calls: connect, upgrade send, header
        # recv loop (≥1), stdin write, output recv loop (≥1).
        self.assertGreaterEqual(fake_sock.settimeout.call_count, 5)
        # Every timeout value passed must be positive (deadline has not expired).
        for call_args in fake_sock.settimeout.call_args_list:
            timeout_val = call_args[0][0]
            self.assertGreater(timeout_val, 0, "settimeout called with non-positive value")


# ── TestContainerArchive ──────────────────────────────────────────────────────

class TestContainerArchive(unittest.TestCase):
    """container_archive_put and container_archive_get: success paths."""

    def _make_client(self):
        try:
            from podman import PodmanClient
        except ModuleNotFoundError:
            from transport.podman import PodmanClient
        pc = PodmanClient.__new__(PodmanClient)
        pc._sock_path = "/fake.sock"
        pc._c = MagicMock()
        return pc

    def test_archive_put_success(self):
        """archive_put: 200 OK should not raise."""
        pc = self._make_client()
        put_resp = _response(200, b"")
        put_resp.close = MagicMock()
        pc._c.request.return_value = put_resp
        # Should not raise
        pc.container_archive_put("gs-test", "/workspace", b"\x00tar\x00")
        pc._c.request.assert_called_once()

    def test_archive_put_stream_sets_content_length(self):
        pc = self._make_client()
        put_resp = _response(200, b"")
        put_resp.close = MagicMock()
        pc._c.request.return_value = put_resp
        pc.container_archive_put(
            "gs-test", "/workspace", iter((b"first", b"second")), content_length=11
        )
        kwargs = pc._c.request.call_args.kwargs
        self.assertEqual(kwargs["headers"]["Content-Length"], "11")
        self.assertEqual(b"".join(kwargs["content"]), b"firstsecond")

    def test_archive_get_success(self):
        """archive_get: 200 returns a streaming response."""
        pc = self._make_client()
        get_resp = _response(200, b"\x00tar\x00")

        # build_request returns a dummy; send returns get_resp
        pc._c.build_request = MagicMock(return_value=MagicMock())
        pc._c.send = MagicMock(return_value=get_resp)

        result = pc.container_archive_get("gs-test", "/workspace/file.txt")
        self.assertEqual(result.status_code, 200)

    def test_archive_get_error_raises(self):
        """archive_get: non-200 raises RuntimeError."""
        pc = self._make_client()
        err_resp = _response(404, b"not found")
        err_resp.read = MagicMock(return_value=b"not found")

        pc._c.build_request = MagicMock(return_value=MagicMock())
        pc._c.send = MagicMock(return_value=err_resp)

        with self.assertRaises(RuntimeError):
            pc.container_archive_get("gs-test", "/missing")

    def test_archive_get_404_raises_typed_not_found(self):
        """archive_get: HTTP 404 raises ArchivePathNotFound, which is still a RuntimeError."""
        try:
            from podman import ArchivePathNotFound
        except ModuleNotFoundError:
            from transport.podman import ArchivePathNotFound
        pc = self._make_client()
        err_resp = _response(404, b"no such file")
        err_resp.read = MagicMock(return_value=b"no such file")

        pc._c.build_request = MagicMock(return_value=MagicMock())
        pc._c.send = MagicMock(return_value=err_resp)

        with self.assertRaises(ArchivePathNotFound) as ctx:
            pc.container_archive_get("gs-test", "/var/mail/admiral")
        self.assertIsInstance(ctx.exception, RuntimeError)
        self.assertIn("404", str(ctx.exception))

    def test_archive_get_500_is_not_typed_not_found(self):
        """archive_get: non-404 failures stay generic, so they are never read as an absent path."""
        try:
            from podman import ArchivePathNotFound
        except ModuleNotFoundError:
            from transport.podman import ArchivePathNotFound
        pc = self._make_client()
        err_resp = _response(500, b"boom")
        err_resp.read = MagicMock(return_value=b"boom")

        pc._c.build_request = MagicMock(return_value=MagicMock())
        pc._c.send = MagicMock(return_value=err_resp)

        with self.assertRaises(RuntimeError) as ctx:
            pc.container_archive_get("gs-test", "/var/mail/ghost")
        self.assertNotIsInstance(ctx.exception, ArchivePathNotFound)


class TestWorkerRun(unittest.TestCase):
    def test_writable_bundle_worker_has_capped_tmpfs_and_no_network(self):
        try:
            from podman import BUNDLE_STORAGE_ROOT, PodmanClient
        except ModuleNotFoundError:
            from transport.podman import BUNDLE_STORAGE_ROOT, PodmanClient
        pc = PodmanClient.__new__(PodmanClient)
        pc._c = MagicMock()
        pc._c.post.return_value = MagicMock(json=MagicMock(return_value=0), content=b"")
        pc._c.get.return_value = MagicMock(status_code=200, content=b"")
        with patch.object(pc, "_image_exists", return_value=True), \
             patch.object(pc, "_req") as create, \
             patch.object(pc, "container_start"), \
             patch.object(pc, "_demux_stdout", return_value=b"done"):
            result = pc.worker_run(
                "gs-vol-test", ["python3", "/scripts/transfer_raw.py"],
                env={"GA_TRANSFER_SOURCE": "/workspace/.stage/payload"},
                writable=True,
                tmpfs_size_bytes=16 * 1024 * 1024,
            )
        self.assertEqual(result, b"done")
        spec = create.call_args.kwargs["json"]
        self.assertFalse(spec.get("remove", False))
        pc._c.delete.assert_called_once()
        self.assertEqual(spec["user"], "1000:1000")
        self.assertEqual(spec["env"]["GA_TRANSFER_SOURCE"], "/workspace/.stage/payload")
        self.assertEqual(spec["netns"], {"nsmode": "none"})
        self.assertEqual(spec["mounts"][0]["type"], "tmpfs")
        self.assertEqual(spec["mounts"][0]["destination"], BUNDLE_STORAGE_ROOT)
        self.assertIn("size=16777216", spec["mounts"][0]["options"])


# ── TestNetworkOps ────────────────────────────────────────────────────────────

class TestNetworkOps(unittest.TestCase):
    """network_create, network_connect, network_disconnect: success paths."""

    def _make_client(self):
        try:
            from podman import PodmanClient
        except ModuleNotFoundError:
            from transport.podman import PodmanClient
        pc = PodmanClient.__new__(PodmanClient)
        pc._sock_path = "/fake.sock"
        pc._c = MagicMock()
        return pc

    def test_network_create_success(self):
        """network_create: 201 does not raise."""
        pc = self._make_client()
        pc._req = MagicMock(return_value={})
        pc.network_create("ghost-net")
        pc._req.assert_called_once()

    def test_network_create_409_idempotent(self):
        """network_create: 409 (already exists) is silently ignored."""
        pc = self._make_client()
        err = _status_error(409)
        pc._req = MagicMock(side_effect=err)
        # Should not raise
        pc.network_create("ghost-net")

    def test_network_connect_success(self):
        """network_connect: 204 does not raise."""
        pc = self._make_client()
        pc._c.post.return_value = _response(204, b"")
        pc.network_connect("gs-test", "ghost-net")
        pc._c.post.assert_called_once()

    def test_network_connect_409_idempotent(self):
        """network_connect: 409 (already connected) is silently ignored."""
        pc = self._make_client()
        pc._c.post.return_value = _response(409, b"already connected")
        # Should not raise
        pc.network_connect("gs-test", "ghost-net")

    def test_network_disconnect_success(self):
        """network_disconnect: 204 does not raise."""
        pc = self._make_client()
        pc._c.post.return_value = _response(204, b"")
        pc.network_disconnect("gs-test", "ghost-net")
        pc._c.post.assert_called_once()


# ── TestVolumeOps ─────────────────────────────────────────────────────────────

class TestVolumeOps(unittest.TestCase):
    """volume_create and volume_remove: success paths."""

    def _make_client(self):
        try:
            from podman import PodmanClient
        except ModuleNotFoundError:
            from transport.podman import PodmanClient
        pc = PodmanClient.__new__(PodmanClient)
        pc._sock_path = "/fake.sock"
        pc._c = MagicMock()
        return pc

    def test_volume_create_success(self):
        """volume_create: 201 does not raise."""
        pc = self._make_client()
        pc._req = MagicMock(return_value={})
        pc.volume_create("gs-vol-test")
        pc._req.assert_called_once()

    def test_volume_create_409_idempotent(self):
        """volume_create: 409 (already exists) is silently ignored."""
        pc = self._make_client()
        err = _status_error(409)
        pc._req = MagicMock(side_effect=err)
        pc.volume_create("gs-vol-test")

    def test_volume_remove_success(self):
        """volume_remove: 200 does not raise."""
        pc = self._make_client()
        del_resp = _response(200, b"")
        pc._c.delete.return_value = del_resp
        pc.volume_remove("gs-vol-test")
        pc._c.delete.assert_called_once()

    def test_volume_remove_404_idempotent(self):
        """volume_remove: 404 (already gone) is silently ignored."""
        pc = self._make_client()
        del_resp = _response(404, b"")
        pc._c.delete.return_value = del_resp
        # Should not raise
        pc.volume_remove("gs-vol-missing")


# ── TestSocketFailure ─────────────────────────────────────────────────────────

class TestSocketFailure(unittest.TestCase):
    """Socket failures (connection refused) raise a structured exception."""

    def test_socket_unavailable_raises_runtime_error(self):
        """When the Podman socket does not exist, _get_podman raises RuntimeError."""
        try:
            from podman import _get_podman  # container flat /app/
        except ModuleNotFoundError:
            from transport.podman import _get_podman  # local dev

        with patch("os.path.exists", return_value=False):
            with patch("pathlib.Path.exists", return_value=False):
                # Reset singleton
                try:
                    import podman as _pm
                except ModuleNotFoundError:
                    from transport import podman as _pm
                _pm._podman = None
                with self.assertRaises(RuntimeError) as ctx:
                    _get_podman()
                self.assertIn("socket", str(ctx.exception).lower())


# ── Task 1.3: FakePodmanClient interface parity ───────────────────────────────

class TestFakePodmanClientParity(unittest.TestCase):
    """Every abstract method of ContainerRuntime (the interface) exists on
    FakePodmanClient with a compatible signature (same positional params
    excluding 'self').

    We test parity against ContainerRuntime (the ABC) rather than PodmanClient
    directly because PodmanClient contains non-interface methods
    (e.g. container_exec_pty_stdin, worker_run helpers) that are not part of the
    contract FakePodmanClient is expected to satisfy.
    """

    def test_all_abstract_methods_present_with_compatible_signatures(self):
        try:
            from podman import ContainerRuntime  # container flat /app/
        except ModuleNotFoundError:
            from transport.podman import ContainerRuntime  # local dev
        from tests.fakes import FakePodmanClient

        # Collect only the abstractmethods from the ABC
        abc_methods = {
            name: method
            for name, method in inspect.getmembers(ContainerRuntime, predicate=inspect.isfunction)
            if not name.startswith("_")
        }
        fake_methods = {
            name: method
            for name, method in inspect.getmembers(FakePodmanClient, predicate=inspect.isfunction)
            if not name.startswith("_")
        }

        for name, real_fn in abc_methods.items():
            with self.subTest(method=name):
                self.assertIn(
                    name, fake_methods,
                    f"FakePodmanClient is missing interface method: {name}",
                )
                real_sig = inspect.signature(real_fn)
                fake_sig = inspect.signature(fake_methods[name])

                real_params = [
                    p for p in real_sig.parameters.values()
                    if p.name != "self"
                ]
                fake_params = [
                    p for p in fake_sig.parameters.values()
                    if p.name != "self"
                ]

                # Compare required positional-or-keyword params (no defaults)
                real_required = [
                    p.name for p in real_params
                    if p.default is inspect.Parameter.empty
                    and p.kind in (
                        inspect.Parameter.POSITIONAL_ONLY,
                        inspect.Parameter.POSITIONAL_OR_KEYWORD,
                    )
                ]
                fake_required = [
                    p.name for p in fake_params
                    if p.default is inspect.Parameter.empty
                    and p.kind in (
                        inspect.Parameter.POSITIONAL_ONLY,
                        inspect.Parameter.POSITIONAL_OR_KEYWORD,
                    )
                ]

                self.assertEqual(
                    real_required, fake_required,
                    f"{name}: ABC required params {real_required} != fake {fake_required}",
                )


class TestHostMemoryHelpers(unittest.TestCase):
    def setUp(self):
        import transport.podman as podman_module

        self.podman_module = podman_module
        self.get_memory = podman_module._get_host_memory_gb
        self.get_memory_cached = podman_module._get_host_memory_gb_cached
        self.parse_meminfo = podman_module._parse_linux_mem_available_gb

    def test_parse_memavailable_converts_kib_to_gib(self):
        meminfo = "MemTotal: 8388608 kB\nMemFree: 1048576 kB\nMemAvailable: 6553600 kB\n"
        self.assertEqual(self.parse_meminfo(meminfo), 6.2)

    def test_linux_reads_memavailable_without_calling_podman_info(self):
        import transport.podman as podman_module

        podman = MagicMock()
        with (
            patch.object(podman_module.sys, "platform", "linux"),
            patch.object(
                podman_module.Path,
                "read_text",
                return_value="MemFree: 1048576 kB\nMemAvailable: 6553600 kB\n",
            ),
        ):
            self.assertEqual(self.get_memory(podman), 6.2)
        podman.system_info.assert_not_called()

    def test_non_linux_uses_podman_info_and_prefers_memavailable(self):
        podman = MagicMock()
        podman.system_info.return_value = {
            "host": {"memAvailable": 4 * (1024 ** 3), "memFree": 1 * (1024 ** 3)}
        }
        with patch.object(self.podman_module.sys, "platform", "darwin"):
            self.assertEqual(self.get_memory(podman), 4.0)
        podman.system_info.assert_called_once_with()

    def test_linux_missing_or_malformed_memavailable_raises(self):
        for meminfo in (
            "MemTotal: 8388608 kB\nMemFree: 1048576 kB\n",
            "MemAvailable: not-a-number kB\n",
            "MemAvailable: 1000 MB\n",
            "MemAvailable: -1 kB\n",
        ):
            with self.subTest(meminfo=meminfo), self.assertRaisesRegex(
                RuntimeError, "MemAvailable"
            ):
                self.parse_meminfo(meminfo)

    def test_linux_proc_read_failure_is_unavailable_in_cached_reporting_helper(self):
        podman = MagicMock()
        with (
            patch.object(self.podman_module, "_host_memory_cache", None),
            patch.object(self.podman_module.sys, "platform", "linux"),
            patch.object(self.podman_module.Path, "read_text", side_effect=OSError("denied")),
        ):
            self.assertIsNone(self.get_memory_cached(podman))
        podman.system_info.assert_not_called()


if __name__ == "__main__":
    unittest.main()
