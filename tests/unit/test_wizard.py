"""Unit tests for bin/lib/wizard.py.

Tests run without terminal, Podman, or any live transport.
I/O is injected via input_fn/print_fn parameters.

Coverage:
(a) Unknown backend re-prompts rather than exiting.
(b) Existing config with _overwrite=n returns without writing.
(c) kiro backend prompts for identity-provider URL.
(d) post-install auth skips already-configured backends.
"""
from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock, call

import pytest

from bin.lib.wizard import interactive_setup, post_install_auth


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_inputs(*responses: str):
    """Return an input_fn that feeds canned responses one at a time."""
    it = iter(responses)

    def _input(prompt: str = "") -> str:
        try:
            return next(it)
        except StopIteration:
            return ""

    return _input


def _make_print() -> tuple[list[str], callable]:
    """Return (log, print_fn)."""
    log: list[str] = []

    def _print(*args, **kwargs) -> None:
        log.append(" ".join(str(a) for a in args))

    return log, _print


# ---------------------------------------------------------------------------
# (a) Unknown backend re-prompts
# ---------------------------------------------------------------------------

class TestUnknownBackendReprompts:
    def test_unknown_default_backend_reprompts(self, tmp_path: Path) -> None:
        """An unknown default backend should print an error and prompt again."""
        log, print_fn = _make_print()
        inputs = _make_inputs(
            "badbackend",  # first answer: unknown
            "kiro",        # second answer: valid
            "",            # no extra backends
        )
        env = {"GHOSTSHIP_DIR": str(tmp_path)}
        result = interactive_setup(env, input_fn=inputs, print_fn=print_fn)
        assert result["ga_crew_agent"] == "kiro"
        assert any("Unknown backend" in line for line in log)

    def test_valid_backend_accepted_first_try(self, tmp_path: Path) -> None:
        inputs = _make_inputs("kiro", "")
        log, print_fn = _make_print()
        env = {"GHOSTSHIP_DIR": str(tmp_path)}
        result = interactive_setup(env, input_fn=inputs, print_fn=print_fn)
        assert result["ga_crew_agent"] == "kiro"
        assert not any("Unknown backend" in line for line in log)

    def test_unknown_extra_backend_reprompts(self, tmp_path: Path) -> None:
        inputs = _make_inputs(
            "kiro",         # default backend
            "alien",        # unknown extra
            "",             # blank = no extras
        )
        log, print_fn = _make_print()
        env = {"GHOSTSHIP_DIR": str(tmp_path)}
        result = interactive_setup(env, input_fn=inputs, print_fn=print_fn)
        assert result["ga_crew_agent"] == "kiro"
        assert any("Unknown backend" in line for line in log)


# ---------------------------------------------------------------------------
# (b) Existing config with overwrite=n returns without writing
# ---------------------------------------------------------------------------

class TestExistingConfigNotOverwritten:
    def test_no_overwrite_keeps_existing_file(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "config"
        config_dir.mkdir()
        yaml_path = config_dir / "ghostship.yaml"
        yaml_path.write_text("# original\n", encoding="utf-8")

        inputs = _make_inputs(
            "kiro",  # default backend
            "",      # no extras
            "n",     # overwrite? → no
        )
        log, print_fn = _make_print()
        env = {"GHOSTSHIP_DIR": str(tmp_path)}
        result = interactive_setup(env, input_fn=inputs, print_fn=print_fn)

        assert yaml_path.read_text(encoding="utf-8") == "# original\n"
        assert result["wrote_config"] is False
        assert any("Keeping existing" in line for line in log)

    def test_overwrite_yes_replaces_file(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "config"
        config_dir.mkdir()
        yaml_path = config_dir / "ghostship.yaml"
        yaml_path.write_text("# old\n", encoding="utf-8")

        inputs = _make_inputs(
            "kiro",  # default backend
            "",      # no extras
            "",      # identity provider URL (blank)
            "y",     # overwrite? → yes
        )
        log, print_fn = _make_print()
        env = {"GHOSTSHIP_DIR": str(tmp_path)}
        result = interactive_setup(env, input_fn=inputs, print_fn=print_fn)

        assert yaml_path.read_text(encoding="utf-8") != "# old\n"
        assert result["wrote_config"] is True


# ---------------------------------------------------------------------------
# (c) kiro backend prompts for identity-provider URL
# ---------------------------------------------------------------------------

class TestKiroIdentityProviderPrompt:
    def test_kiro_prompts_for_identity_provider(self, tmp_path: Path) -> None:
        inputs = _make_inputs(
            "kiro",                            # default backend
            "",                                # no extras
            "https://identity.example.com",    # identity provider URL
            "us-east-1",                       # region
        )
        log, print_fn = _make_print()
        env = {"GHOSTSHIP_DIR": str(tmp_path)}
        result = interactive_setup(env, input_fn=inputs, print_fn=print_fn)

        assert result["kiro_identity_provider"] == "https://identity.example.com"
        assert result["kiro_region"] == "us-east-1"

    def test_kiro_skips_region_when_no_provider(self, tmp_path: Path) -> None:
        inputs = _make_inputs(
            "kiro",   # default backend
            "",       # no extras
            "",       # blank identity provider → no region prompt
        )
        log, print_fn = _make_print()
        env = {"GHOSTSHIP_DIR": str(tmp_path)}
        result = interactive_setup(env, input_fn=inputs, print_fn=print_fn)

        assert result["kiro_identity_provider"] == ""
        assert result["kiro_region"] == ""


# ---------------------------------------------------------------------------
# (d) post-install auth skips already-configured backends
# ---------------------------------------------------------------------------

class TestPostInstallAuth:
    def test_skips_configured_backends(self, tmp_path: Path) -> None:
        log, print_fn = _make_print()
        login_calls: list = []

        def _mock_run(cmd, **kwargs):
            if cmd[1:3] == ["auth", "status"]:
                return subprocess.CompletedProcess(
                    cmd, 0,
                    stdout='{"kiro": {"configured": true}, "claude": {"configured": false}}',
                    stderr="",
                )
            if cmd[1:3] == ["auth", "login"]:
                login_calls.append(cmd[3])
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        env = {"GA_CREW_AGENT": "kiro,claude"}
        post_install_auth(
            env,
            str(tmp_path / "ghostship"),
            print_fn=print_fn,
            run=_mock_run,
        )

        assert "claude" in login_calls
        assert "kiro" not in login_calls

    def test_offers_login_when_status_call_fails(self, tmp_path: Path) -> None:
        """If ghostship auth status fails, offer login for all backends."""
        log, print_fn = _make_print()
        login_calls: list = []

        def _mock_run(cmd, **kwargs):
            if cmd[1:3] == ["auth", "status"]:
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="error")
            if cmd[1:3] == ["auth", "login"]:
                login_calls.append(cmd[3])
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        env = {"GA_CREW_AGENT": "kiro"}
        post_install_auth(
            env,
            str(tmp_path / "ghostship"),
            print_fn=print_fn,
            run=_mock_run,
        )

        assert "kiro" in login_calls

    def test_all_configured_skips_all(self, tmp_path: Path) -> None:
        log, print_fn = _make_print()
        login_calls: list = []

        def _mock_run(cmd, **kwargs):
            if cmd[1:3] == ["auth", "status"]:
                return subprocess.CompletedProcess(
                    cmd, 0,
                    stdout='{"kiro": {"configured": true}}',
                    stderr="",
                )
            if cmd[1:3] == ["auth", "login"]:
                login_calls.append(cmd[3])
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        env = {"GA_CREW_AGENT": "kiro"}
        post_install_auth(
            env,
            str(tmp_path / "ghostship"),
            print_fn=print_fn,
            run=_mock_run,
        )

        assert login_calls == []
        assert any("already configured" in line for line in log)


# ── TRN-378: optional hidden API-key entry ───────────────────────────────────


def _write_config_inputs(tmp_path, overwrite=None):
    """Inputs for the standard config write: backend, no extras, blank IPP."""
    return ["kiro", "", ""]


class TestHiddenApiKeyEntry:
    def test_hidden_entry_returns_key_without_echoing(self, tmp_path: Path) -> None:
        inputs = _make_inputs("kiro", "", "")
        log, print_fn = _make_print()
        secrets = []

        def secret_fn(prompt):
            secrets.append(prompt)
            return "hidden-key-123"

        env = {"GHOSTSHIP_DIR": str(tmp_path)}
        result = interactive_setup(
            env,
            input_fn=inputs,
            print_fn=print_fn,
            secret_fn=secret_fn,
            prompt_api_key=True,
        )

        assert result["api_key"] == "hidden-key-123"
        # Secret was read through the injected non-echoing secret_fn, never via input_fn/print_fn.
        assert secrets, "secret_fn was never asked"
        assert not any("hidden-key-123" in line for line in log)

    def test_getpass_echo_fallback_skips_key(self, tmp_path: Path, monkeypatch) -> None:
        import getpass
        import warnings

        def getpass_with_echo_fallback(prompt):
            warnings.warn("echo unavailable", getpass.GetPassWarning)
            return "must-not-be-read"

        monkeypatch.setattr(getpass, "getpass", getpass_with_echo_fallback)
        inputs = _make_inputs("kiro", "", "")
        log, print_fn = _make_print()
        result = interactive_setup(
            {"GHOSTSHIP_DIR": str(tmp_path)},
            input_fn=inputs,
            print_fn=print_fn,
            prompt_api_key=True,
        )

        assert result["api_key"] == ""
        assert any("key skipped" in line for line in log)

    def test_standalone_setup_does_not_prompt_for_unforwardable_key(
        self, monkeypatch, capsys, tmp_path: Path
    ) -> None:
        import sys
        import bin.lib.wizard as wizard_module

        captured = {}

        def fake_setup(env, **kwargs):
            captured.update(kwargs)
            return {
                "ga_crew_agent": "kiro",
                "kiro_identity_provider": "",
                "kiro_region": "",
                "openai_base_url": "",
                "api_key": "not-forwarded",
                "wrote_config": True,
            }

        monkeypatch.setattr(wizard_module, "interactive_setup", fake_setup)
        monkeypatch.setattr(
            sys, "argv", ["wizard.py", "--mode", "setup", "--ghostship-dir", str(tmp_path)]
        )
        wizard_module.main()

        assert captured["prompt_api_key"] is False
        assert "not-forwarded" not in capsys.readouterr().out

    def test_blank_entry_preserves_existing_config(self, tmp_path: Path) -> None:
        config_dir = tmp_path / "config"
        config_dir.mkdir()
        yaml_path = config_dir / "ghostship.yaml"
        yaml_path.write_text("# original\n", encoding="utf-8")

        inputs = _make_inputs("kiro", "", "", "n")  # backend, extras, IPP, overwrite=n
        log, print_fn = _make_print()

        def secret_fn(prompt):
            return ""

        env = {"GHOSTSHIP_DIR": str(tmp_path)}
        result = interactive_setup(
            env,
            input_fn=inputs,
            print_fn=print_fn,
            secret_fn=secret_fn,
            prompt_api_key=True,
        )

        assert result["api_key"] == ""
        assert yaml_path.read_text(encoding="utf-8") == "# original\n"
        assert result["wrote_config"] is False

    def test_key_is_never_written_into_config(self, tmp_path: Path) -> None:
        inputs = _make_inputs("kiro", "", "")  # backend, extras, IPP
        log, print_fn = _make_print()

        def secret_fn(prompt):
            return "never-in-the-file-9"

        env = {"GHOSTSHIP_DIR": str(tmp_path)}
        result = interactive_setup(
            env,
            input_fn=inputs,
            print_fn=print_fn,
            secret_fn=secret_fn,
            prompt_api_key=True,
        )

        assert result["api_key"] == "never-in-the-file-9"
        assert result["wrote_config"] is True
        assert "never-in-the-file-9" not in (tmp_path / "config" / "ghostship.yaml").read_text(encoding="utf-8")

    def test_prompt_skipped_when_disabled(self, tmp_path: Path) -> None:
        inputs = _make_inputs("kiro", "", "")
        log, print_fn = _make_print()

        def secret_fn(prompt):  # must never be called
            raise AssertionError("secret_fn must not be called when prompt_api_key=False")

        env = {"GHOSTSHIP_DIR": str(tmp_path)}
        result = interactive_setup(
            env,
            input_fn=inputs,
            print_fn=print_fn,
            secret_fn=secret_fn,
            prompt_api_key=False,
        )

        assert result["api_key"] == ""
        assert result["wrote_config"] is True
