"""Exercise IP-bound session provisioning over real IPv4 and IPv6 sockets."""

import json
import socket
import threading
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

import pytest

from transport import prepare_loopback_session as session


class Gateway(BaseHTTPRequestHandler):
    def do_GET(self):
        self.respond()

    def do_POST(self):
        self.respond()

    def respond(self):
        path = urlsplit(self.path)
        cookie = f"{session.COOKIE_NAME}=bound-{self.client_address[0]}"
        if path.path == "/":
            self.send_response(200)
            if path.query:
                self.send_header("Set-Cookie", cookie + "; Path=/")
        else:
            self.send_response(200 if self.headers.get("Cookie") == cookie else 403)
        self.end_headers()

    def log_message(self, *_args):
        pass


class IPv6Server(ThreadingHTTPServer):
    address_family = socket.AF_INET6

    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        super().server_bind()


@pytest.fixture
def provisioner(tmp_path, monkeypatch):
    state = tmp_path / "session.json"
    helper = tmp_path / "helper"
    helper.write_text("old helper")
    monkeypatch.setattr(session, "STATE", state)
    monkeypatch.setattr(session, "HELPER", helper)
    monkeypatch.setattr(session.subprocess, "check_output", lambda *a, **kw: "token=synthetic")
    monkeypatch.delenv("KIROCREW_CORS_ORIGINS", raising=False)

    with ExitStack() as stack:
        def listen(*addresses):
            port = 0
            for address in addresses:
                factory = ThreadingHTTPServer if address == "127.0.0.1" else IPv6Server
                try:
                    server = stack.enter_context(factory((address, port), Gateway))
                except OSError as exc:
                    pytest.skip(f"Loopback unavailable: {exc}")
                port = server.server_port
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                stack.callback(server.shutdown)
            monkeypatch.setattr(session, "PORT", port)
        yield listen, state, helper


@pytest.mark.parametrize("addresses,expected", [
    (("127.0.0.1",), "127.0.0.1"),
    (("::1",), "::1"),
    (("127.0.0.1", "::1"), "127.0.0.1"),
])
def test_provision_on_available_family(provisioner, addresses, expected):
    listen, state, helper = provisioner
    listen(*addresses)
    pair = session.prepare({"helper": "new helper"})
    assert pair["address"] == expected
    assert json.loads(state.read_text()) == pair
    assert state.stat().st_mode & 0o777 == 0o600
    assert helper.read_text() == "new helper"
    assert helper.stat().st_mode & 0o777 == 0o755


def test_carrier_mismatch_and_legacy_upgrade(provisioner):
    listen, state, _ = provisioner
    listen("127.0.0.1", "::1")
    opener = build_opener(ProxyHandler({}), session.NoRedirect())
    v6 = session.mint(opener, "::1")
    assert v6 is not None
    assert not session.valid_session(opener, {**v6, "address": "127.0.0.1"})
    # A legacy record has a cookie but no bound address.
    pair = session.prepare({"session": {"cookie": v6["cookie"]}, "helper": "upgraded"})
    assert pair["address"] == "127.0.0.1"
    assert session.valid_session(opener, pair)
    req = session.request.Request(session.base_url(pair["address"]) + "/api/spawn",
        data=b'{"agent":"spectre"}', headers={
            "Cookie": f"{session.COOKIE_NAME}={pair['cookie']}",
        })
    with opener.open(req, timeout=2) as response:
        assert response.status == 200
    assert json.loads(state.read_text()) == pair


def test_unavailable_family_does_not_publish(provisioner, monkeypatch):
    _, state, helper = provisioner
    monkeypatch.setattr(session, "mint", lambda *a: None)
    with pytest.raises(RuntimeError, match="No usable"):
        session.prepare({"helper": "new helper"})
    assert not state.exists()
    assert helper.read_text() == "old helper"


def test_atomic_publish_failure_leaves_previous_file(provisioner, monkeypatch):
    listen, state, _ = provisioner
    listen("127.0.0.1")
    state.write_text("previous")
    original = session.publish
    def reject_state(path, payload, mode):
        if path == state:
            raise OSError("read-only")
        original(path, payload, mode)
    monkeypatch.setattr(session, "publish", reject_state)
    with pytest.raises(OSError):
        session.prepare({"helper": "new helper"})
    assert state.read_text() == "previous"


def test_concurrent_provisioning_serializes_registry_and_publication(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from unittest.mock import Mock

    from transport import lifecycle

    helper = tmp_path / "spawn"
    helper.write_text("managed helper")
    entry = {"container": "gs-crew", "internal_cookie": "legacy"}
    registry = Mock()
    registry.__enter__ = Mock(return_value=registry)
    registry.__exit__ = Mock(return_value=False)
    registry._reg = {"crews": {"crew": entry}}
    monkeypatch.setattr(lifecycle, "registry", registry)
    monkeypatch.setattr(lifecycle, "_SPAWN_HELPER_PATH", helper)

    pair = {"version": 1, "address": "127.0.0.1", "cookie": "new-cookie"}
    seen = []

    def provision(container, command, stdin, *, timeout):
        seen.append(json.loads(stdin)["session"])
        return json.dumps(pair)

    podman = Mock()
    podman.container_exec_stdin.side_effect = provision
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(lifecycle._prepare_internal_session, "gs-crew", "crew", podman=podman)
            for _ in range(2)
        ]
        assert all(f.result(timeout=5) for f in futures)
    assert seen == [None, pair]
    assert entry["internal_session"] == pair
    assert "internal_cookie" not in entry


def test_captain_holds_when_provisioning_fails(monkeypatch):
    from unittest.mock import Mock

    from transport import captain_engine

    lifecycle = Mock()
    lifecycle._to_crew.return_value.enrolled_agents = ["raven"]
    lifecycle._to_crew.return_value.container = "gs-crew"
    lifecycle._prepare_internal_session.return_value = False
    monkeypatch.setattr(captain_engine, "_lc", lambda: lifecycle)

    with pytest.raises(RuntimeError, match="Captain held"):
        captain_engine._dispatch_captain_checkin({}, "crew")
    lifecycle._crew_api_with_recovery.assert_not_called()
