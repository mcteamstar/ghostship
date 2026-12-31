"""Exercise profile-aware Kiro login routes with a synthetic provider boundary."""

import time
from unittest.mock import Mock

from starlette.applications import Starlette
from starlette.routing import Route
from starlette.testclient import TestClient

from tests.fakes import FakeKasGateway, FakePodmanClient
from transport import kas_login_api, lifecycle, login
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


def _kas_app():
    return Starlette(routes=[
        Route("/login/kiro/builder-id", login._handle_login_kiro_builder_id_post, methods=["POST"]),
        Route("/login/kiro/identity-center", login._handle_login_kiro_identity_center_post, methods=["POST"]),
        Route("/login/kiro", login._handle_login_kiro_get),
        Route("/logout/kiro", login._handle_logout_kiro_post, methods=["POST"]),
    ])


def _kas_flow(monkeypatch, tmp_path, poll_responses, starts):
    store = CredentialStore(tmp_path)
    flow = login.KiroLoginFlow()
    podman = FakePodmanClient()
    name = "ga-login-kas"
    gateway = FakeKasGateway(poll_responses=poll_responses)
    monkeypatch.setattr(login, "_cred_store", store)
    monkeypatch.setattr(login, "KIRO_FLOW", flow)
    monkeypatch.setattr(login, "_get_podman", lambda: podman)
    monkeypatch.setattr(login, "_propagate_credential", lambda *_: [])
    monkeypatch.setattr(login, "_forget_kiro_signin_state", lambda *_: None)
    monkeypatch.setattr(flow, "kas_bundle", Mock(return_value="Zml4dHVyZS12YXVsdA=="))
    monkeypatch.setattr(kas_login_api, "_client", gateway.client_factory)

    def start(_podman, method, provider, profile):
        starts.append((method, provider, profile))
        podman.add_container(name)
        flow._pending = {
            "container": name, "state": "waiting", "started_at": time.time(), "kas": True,
            "login_id": "L1", "base_url": f"http://{name}:5476", "cookie": "owner",
            "method": method, "provider": provider, "profile": profile,
        }
        return {"login_url": "https://login.example.com/device", "code": "TEST"}

    monkeypatch.setattr(lifecycle, "_initiate_login", start)
    return store, flow, podman, name, gateway


def test_builder_id_start_sends_no_provider_settings(tmp_path, monkeypatch):
    starts = []
    _kas_flow(monkeypatch, tmp_path, [{"status": "pending"}], starts)
    with TestClient(_kas_app()) as client:
        response = client.post("/login/kiro/builder-id", json={"profile": "work"})
    assert response.json()["status"] == "pending"
    assert starts == [("builder-id", None, "work")]


def test_identity_center_start_carries_start_url_and_region(tmp_path, monkeypatch):
    starts = []
    _kas_flow(monkeypatch, tmp_path, [{"status": "pending"}], starts)
    with TestClient(_kas_app()) as client:
        response = client.post("/login/kiro/identity-center", json={
            "start_url": "https://d-1234567890.awsapps.com/start/#/",
            "region": "us-east-1",
            "profile": "work",
        })
    assert response.status_code == 200
    assert starts == [("identity-center",
                       {"start_url": "https://d-1234567890.awsapps.com/start/#/", "region": "us-east-1"},
                       "work")]


def test_pending_poll_keeps_the_flow_and_stores_nothing(tmp_path, monkeypatch):
    starts = []
    store, flow, podman, name, gateway = _kas_flow(monkeypatch, tmp_path, [{"status": "pending"}], starts)
    with TestClient(_kas_app()) as client:
        client.post("/login/kiro/builder-id", json={"profile": "work"})
        assert client.get("/login/kiro?profile=work").json()["status"] == "pending"
    assert flow._pending is not None
    assert store.get("kiro", "work") is None


def test_authorized_poll_stores_the_vault_under_the_profile(tmp_path, monkeypatch):
    starts = []
    store, flow, podman, name, gateway = _kas_flow(monkeypatch, tmp_path, [{"status": "authorized"}], starts)
    with TestClient(_kas_app()) as client:
        client.post("/login/kiro/builder-id", json={"profile": "work"})
        assert client.get("/login/kiro?profile=work").json()["status"] == "complete"
    assert flow._pending is None
    assert store.get("kiro", "work")["payload"] == b"Zml4dHVyZS12YXVsdA=="
    assert not podman.container_exists(name)


def test_profile_choice_is_answered_then_the_sign_in_completes(tmp_path, monkeypatch):
    profile_arn = "arn:aws:codewhisperer:us-east-1:111111111111:profile/work"
    starts = []
    responses = [
        {"status": "choose_profile", "profiles": [{"arn": profile_arn}]},
        {"status": "authorized"},
    ]
    store, flow, podman, name, gateway = _kas_flow(monkeypatch, tmp_path, responses, starts)
    with TestClient(_kas_app()) as client:
        client.post("/login/kiro/builder-id", json={"profile": "work"})
        assert client.get("/login/kiro?profile=work").json()["status"] == "complete"
    polls = [body for method, path, body in gateway.requests if path == "/api/kas-login/poll"]
    assert polls == [{"login_id": "L1"}, {"login_id": "L1", "profile_arn": profile_arn}]
    assert store.get("kiro", "work") is not None


def test_expired_poll_ends_the_sign_in_and_removes_its_container(tmp_path, monkeypatch):
    starts = []
    store, flow, podman, name, gateway = _kas_flow(monkeypatch, tmp_path, [{"status": "expired"}], starts)
    with TestClient(_kas_app()) as client:
        client.post("/login/kiro/builder-id", json={"profile": "work"})
        response = client.get("/login/kiro?profile=work")
    assert response.status_code == 502
    assert response.json()["status"] == "error"
    assert flow._pending is None
    assert store.get("kiro", "work") is None
    assert not podman.container_exists(name)


def test_gateway_error_poll_ends_the_sign_in(tmp_path, monkeypatch):
    starts = []
    store, flow, podman, name, gateway = _kas_flow(
        monkeypatch, tmp_path, [{"status": "error", "error": "Kiro auth service is unreachable."}], starts)
    with TestClient(_kas_app()) as client:
        client.post("/login/kiro/builder-id", json={"profile": "work"})
        response = client.get("/login/kiro?profile=work")
    assert response.status_code == 502
    assert "unreachable" in response.json()["error"]
    assert flow._pending is None
    assert not podman.container_exists(name)


def test_logout_cancels_a_pending_sign_in_at_the_gateway(tmp_path, monkeypatch):
    starts = []
    store, flow, podman, name, gateway = _kas_flow(monkeypatch, tmp_path, [{"status": "pending"}], starts)
    with TestClient(_kas_app()) as client:
        client.post("/login/kiro/builder-id", json={"profile": "work"})
        client.post("/logout/kiro?profile=work")
    assert ("POST", "/api/kas-login/cancel", {"login_id": "L1"}) in gateway.requests
    assert flow._pending is None
    assert not podman.container_exists(name)

