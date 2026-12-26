"""TRN-439: launch waits for built-in agent files before reporting ready.

The helper is exercised directly against the fake podman. The teardown path
reuses ``_cleanup_crew`` from the lifecycle module.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from tests.fakes import FakePodmanClient
from transport import launcher
from transport.lifecycle import _cleanup_crew

CONTAINER = "gs-agents"
AGENTS = "/home/kirocrew/.kiro/agents"
SCRIPTS = "/scripts"
CHECK = f"python3 {SCRIPTS}/check_gateway_ready.py {AGENTS}"


class _Responses:
    """Return the scripted answers in order, then the last one forever."""

    def __init__(self, *answers: str) -> None:
        self._answers = list(answers)

    def __call__(self, name, cmd, env=None):
        if len(self._answers) > 1:
            return self._answers.pop(0)
        return self._answers[0]


class TestWaitAgentFiles:

    def setup_method(self) -> None:
        self.podman = FakePodmanClient()
        self.podman.add_container(CONTAINER, running=True)

    def _wait(self, timeout: float) -> bool:
        return launcher._wait_agent_files(
            self.podman, CONTAINER, AGENTS, SCRIPTS, timeout=timeout,
        )

    def test_returns_true_when_agents_present_on_first_check(self):
        self.podman.container_exec = _Responses("ready\n")
        with patch.object(launcher.time, "sleep") as sleep:
            assert self._wait(timeout=60) is True
        sleep.assert_not_called()

    def test_returns_true_when_agents_appear_on_a_later_poll(self):
        self.podman.container_exec = _Responses("wait", "wait", "ready\n")
        with patch.object(launcher.time, "sleep") as sleep:
            assert self._wait(timeout=60) is True
        assert sleep.call_count == 2

    def test_returns_false_when_agents_never_appear(self):
        self.podman.container_exec = _Responses("wait")
        with patch.object(launcher.time, "sleep"), \
                patch.object(launcher.time, "monotonic",
                             side_effect=[0.0, 0.0, 61.0]):
            assert self._wait(timeout=60) is False

    def test_polls_the_agents_check_script(self):
        self.podman.container_exec = MagicMock(return_value="ready")
        self._wait(timeout=60)
        self.podman.container_exec.assert_called_once_with(CONTAINER, [
            "python3", f"{SCRIPTS}/check_gateway_ready.py", AGENTS,
        ])


class TestTeardownOnMissingAgents:
    """The launch failure path removes the container, both volumes, and the
    admiral secret, so a failed launch leaves nothing behind."""

    def setup_method(self) -> None:
        self.podman = FakePodmanClient()
        self.podman.add_container(CONTAINER, running=True)
        self.podman.volume_create("gs-vol-agents")
        self.podman.volume_create("gs-home-agents")
        self.podman.secret_create("admiral-pubkey-agents", b"ssh-ed25519 AAAA")

    def test_cleanup_removes_container_volumes_and_secret(self):
        _cleanup_crew(self.podman, CONTAINER, "gs-vol-agents", "gs-home-agents")
        assert not self.podman.container_exists(CONTAINER)
        assert "gs-vol-agents" not in self.podman._volumes
        assert "gs-home-agents" not in self.podman._volumes
        assert "admiral-pubkey-agents" not in self.podman._secrets
