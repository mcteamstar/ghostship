"""Exercise profile-aware Kiro login routes with a synthetic provider boundary."""

import time
from unittest.mock import Mock

from starlette.applications import Starlette
from starlette.routing import Route
from starlette.testclient import TestClient

from tests.fakes import FakePodmanClient
from transport import lifecycle, login
from transport.credentials import CredentialStore


def test_named_kiro_key_and_device_login_are_independent(tmp_path, monkeypatch):
    store = CredentialStore(tmp_path)
    flow = login.KiroLoginFlow()
    podman = FakePodmanClient()
    name = "ga-login-fixture"
    bundle_b64 = "Zml4dHVyZS12YXVsdC1idW5kbGU="
    monkeypatch.setattr(login, "_cred_store", store)
    monkeypatch.setattr(login, "KIRO_FLOW", flow)
    monkeypatch.setattr(login, "_get_podman", lambda: podman)
    monkeypatch.setattr(login, "_propagate_credential", lambda *_: [])
    monkeypatch.setattr(login, "_forget_kiro_signin_state", lambda *_: None)

    def start(_podman, method, provider, profile):
        assert (method, provider, profile) == ("builder-id", None, "work")
        podman.add_container(name)
        flow._pending = {
            "container": name,
            "state": "waiting",
            "started_at": time.time(),
            "kas": True,
            "login_id": "L1",
            "base_url": f"http://{name}:5476",
            "cookie": "owner",
            "method": "builder-id",
            "provider": None,
            "profile": profile,
        }
        return {"login_url": "https://login.example.com/device", "code": "TEST"}

    monkeypatch.setattr(lifecycle, "_initiate_login", start)
    # The KAS completion path polls the login gateway and then extracts the
    # vault bundle from the container: first poll pending, second authorized.
    monkeypatch.setattr(
        flow, "kas_poll",
        Mock(side_effect=[{"status": "pending"}, {"status": "authorized"}]),
    )
    monkeypatch.setattr(flow, "kas_bundle", Mock(return_value=bundle_b64))
    app = Starlette(routes=[
        Route("/login/kiro/api-key", login._handle_login_kiro_api_key_post, methods=["POST"]),
        Route("/login/kiro/builder-id", login._handle_login_kiro_builder_id_post, methods=["POST"]),
        Route("/login/kiro", login._handle_login_kiro_get),
        Route("/login/kiro/profiles", login._handle_login_kiro_profiles_get),
    ])

    with TestClient(app) as client:
        assert client.post("/login/kiro/api-key", json={"profile": "local", "secret": "fixture-key"}).json()["status"] == "stored"
        assert client.post("/login/kiro/builder-id", json={"profile": "work"}).json()["status"] == "pending"
        assert client.get("/login/kiro?profile=work").json()["status"] == "pending"
        assert client.get("/login/kiro?profile=work").json()["status"] == "complete"
        assert client.get("/login/kiro/profiles").json()["profiles"] == ["local", "work"]
        assert not client.get("/login/kiro").json()["configured"]
    assert not podman.container_exists(name)
    assert store.get("kiro", "local")["payload"] == b"fixture-key"
    assert store.get("kiro", "work")["payload"] == bundle_b64.encode()
