"""Exercise profile-aware Kiro login routes with a synthetic provider boundary."""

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
    monkeypatch.setattr(login, "_cred_store", store)
    monkeypatch.setattr(login, "KIRO_FLOW", flow)
    monkeypatch.setattr(login, "_get_podman", lambda: podman)
    monkeypatch.setattr(login, "_propagate_credential", lambda *_: [])
    monkeypatch.setattr(login, "_forget_kiro_signin_state", lambda *_: None)
    monkeypatch.setattr(lifecycle, "_write_auth_file", Mock(side_effect=AssertionError("named login wrote the default file")))

    def start(_podman, method, provider, profile):
        assert (method, provider, profile) == ("builder-id", None, "work")
        podman.add_container(name)
        flow._pending = {"container": name, "profile": profile}
        return {"login_url": "https://login.example.com/device", "code": "TEST"}

    monkeypatch.setattr(lifecycle, "_initiate_login", start)
    monkeypatch.setattr(lifecycle, "_read_auth_from_crew", Mock(side_effect=[None, "fixture-device-auth"]))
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
    assert store.get("kiro", "work")["payload"] == b"fixture-device-auth"
