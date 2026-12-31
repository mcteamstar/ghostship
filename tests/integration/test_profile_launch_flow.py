"""Exercise actual crew setup against synthetic profile stores and Podman."""
import base64
import io
import tarfile
from unittest.mock import MagicMock

import pytest

from transport import academy, launcher, lifecycle
from transport.credentials import CredentialStore


def _archive(marker):
    result = io.BytesIO()
    with tarfile.open(fileobj=result, mode="w") as archive:
        item = tarfile.TarInfo("auth.json")
        item.size = len(marker)
        archive.addfile(item, io.BytesIO(marker))
    return result.getvalue()


@pytest.mark.parametrize(("backend", "method", "inject_name"), [
    ("codex", "chatgpt", "_inject_codex_auth"),
    ("claude", "oauth", "_inject_claude_auth"),
])
def test_finish_setup_injects_the_selected_profile(tmp_path, monkeypatch, backend, method, inject_name):
    store = CredentialStore(tmp_path)
    first, second = _archive(b"fixture-one"), _archive(b"fixture-two")
    store.put(backend, method, base64.b64encode(first), profile="one")
    store.put(backend, method, base64.b64encode(second), profile="two")
    monkeypatch.setattr(lifecycle, "_cred_store", store)
    inject = MagicMock()
    monkeypatch.setattr(lifecycle, inject_name, inject)
    for name, result in {
        "_wait_gateway": True, "_inject_policy": 1,
        "_mint_cookie": "gateway-cookie", "_prepare_internal_session": None,
        "_prewarm_crew": {"status": "warmed"}, "_secret_identifier": "id",
    }.items():
        monkeypatch.setattr(lifecycle, name, MagicMock(return_value=result))
    for name in ("_patch_crew_config", "_seed_openspec_store", "_patch_models", "_enroll_crew_members"):
        monkeypatch.setattr(lifecycle, name, MagicMock())
    loader = MagicMock()
    loader.copy_all.return_value = {"agents": []}
    monkeypatch.setattr(academy, "AcademyLoader", MagicMock(return_value=loader))
    registry = MagicMock()
    registry.__enter__.return_value = registry
    monkeypatch.setattr(launcher, "registry", registry)
    podman = MagicMock()
    podman.container_exec.return_value = "ready"
    podman.container_inspect.return_value = {}
    service = launcher.CrewLauncher(registry=registry, podman=podman, cfg=lifecycle.cfg)

    for profile, expected in (("one", first), ("two", second)):
        result = service.finish_setup(
            podman, f"crew-{profile}", f"gs-{profile}", "workspace", "home",
            "", admiral_secret="test", backend=backend, acp_profile=profile,
            credential=store.get(backend, profile),
        )
        assert result["acp_profile"] == profile
        assert inject.call_args.args == (podman, f"gs-{profile}", expected)

    # A pre-isolation archive written by the last named login must never be
    # served as the default identity while named profiles exist.
    (tmp_path / f"ga-{backend}-auth").write_bytes(first)
    assert store.get(backend, "default") is None
    with pytest.raises(RuntimeError, match="No usable credential"):
        service.finish_setup(
            podman, "crew-default", "gs-default", "workspace", "home", "",
            admiral_secret="test", backend=backend, acp_profile="default",
            credential=None,
        )

    # With no profile envelopes at all, the legacy archive still supplies the
    # implicit default for installs upgraded from the single-archive layout.
    legacy_root = tmp_path / "legacy-only"
    legacy_root.mkdir()
    (legacy_root / f"ga-{backend}-auth").write_bytes(first)
    legacy_store = CredentialStore(legacy_root)
    monkeypatch.setattr(lifecycle, "_cred_store", legacy_store)
    result = service.finish_setup(
        podman, "crew-default", "gs-default", "workspace", "home", "",
        admiral_secret="test", backend=backend, acp_profile="default",
        credential=legacy_store.get(backend, "default"),
    )
    assert result["acp_profile"] == "default"
    assert inject.call_args.args == (podman, "gs-default", first)


@pytest.mark.parametrize(("method", "payload", "expect_vault", "expect_flag"), [
    ("builder-id", base64.b64encode(b"kas-vault-bundle"), True, False),
    ("identity-center", base64.b64encode(b"kas-vault-bundle"), True, False),
    ("api-key", b"fixture-key", False, True),
])
def test_kiro_setup_installs_the_vault_or_sets_the_key_precedence(
        tmp_path, monkeypatch, method, payload, expect_vault, expect_flag):
    store = CredentialStore(tmp_path)
    store.put("kiro", method, payload, profile="one")
    monkeypatch.setattr(lifecycle, "_cred_store", store)
    inject = MagicMock()
    monkeypatch.setattr(lifecycle, "_inject_auth", inject)
    for name, result in {
        "_wait_gateway": True, "_inject_policy": 1,
        "_mint_cookie": "gateway-cookie", "_prepare_internal_session": None,
        "_prewarm_crew": {"status": "warmed"}, "_secret_identifier": "id",
    }.items():
        monkeypatch.setattr(lifecycle, name, MagicMock(return_value=result))
    patch_config = MagicMock()
    monkeypatch.setattr(lifecycle, "_patch_crew_config", patch_config)
    for name in ("_seed_openspec_store", "_patch_models", "_enroll_crew_members"):
        monkeypatch.setattr(lifecycle, name, MagicMock())
    loader = MagicMock()
    loader.copy_all.return_value = {"agents": []}
    monkeypatch.setattr(academy, "AcademyLoader", MagicMock(return_value=loader))
    registry = MagicMock()
    registry.__enter__.return_value = registry
    monkeypatch.setattr(launcher, "registry", registry)
    podman = MagicMock()
    podman.container_exec.return_value = "ready"
    podman.container_inspect.return_value = {}
    service = launcher.CrewLauncher(registry=registry, podman=podman, cfg=lifecycle.cfg)

    # The launch tool passes a device sign-in's stored bundle as auth_b64 (transport/tools.py).
    auth_b64 = payload.decode("utf-8") if method != "api-key" else ""
    result = service.finish_setup(
        podman, "crew-one", "gs-one", "workspace", "home", auth_b64,
        admiral_secret="test", backend="kiro", acp_profile="one",
        credential=store.get("kiro", "one"),
    )

    assert result["acp_profile"] == "one"
    assert inject.called is expect_vault
    if expect_vault:
        assert inject.call_args.args == (podman, "gs-one", payload.decode("utf-8"))
    assert patch_config.call_args.kwargs["kas_api_key_first"] is expect_flag

