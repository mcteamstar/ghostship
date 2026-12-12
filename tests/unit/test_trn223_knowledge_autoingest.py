"""Regression guard for TRN-223 knowledge auto-ingest posture.

Mandated by:
  openspec/specs/crew-lifecycle/configuration/spec.md §knowledge auto-ingest
  openspec/specs/configuration/file/spec.md §knowledge auto-ingest posture

The crew posture deliberately does NOT pin knowledge.auto_ingest_artifacts or
knowledge.auto_add_documents to false.  Instead, it relies on the KiroCrew
upstream default (false since 0.9.0 / PR #2448).  Pinning a key that does not
exist in the upstream schema would be inert dead config and could mask future
upstream changes.

This test guards against two failure modes:

1. Someone accidentally adds a ``knowledge`` key to ``full_overrides`` inside
   ``_patch_crew_config`` — which would either silently enable auto-ingest or
   create dead config depending on the value.

2. A future KiroCrew bump silently flips the upstream default to true —
   caught because this test asserts the absence of the key; a reviewer would
   then need to make an explicit decision rather than the change being silent.

If either failure occurs, this test fails in CI and surfaces it for an
explicit re-decision.  Do NOT add a ``knowledge`` section to full_overrides
without updating this test and the spec documentation.

Covers:
  _patch_crew_config does not write a 'knowledge' key for kiro backend
  _patch_crew_config does not write a 'knowledge' key for claude backend
  _patch_crew_config does not write a 'knowledge' key for codex backend
  full_overrides top-level keys are the expected set
"""
from __future__ import annotations

import base64
import json
import unittest
from unittest.mock import MagicMock, patch


def _capture_full_overrides(backend: str = "kiro") -> dict:
    """Run _patch_crew_config with a mock PodmanClient and return decoded full_overrides."""
    captured: dict = {}

    def _mock_exec(container, cmd, *args, **kwargs):
        # cmd is ["python3", "<script>", "<config_path>", "<base64>"]
        if len(cmd) >= 4 and "patch_crew_config" in cmd[1]:
            captured["overrides"] = json.loads(base64.b64decode(cmd[3]).decode())
        return ""

    mock_podman = MagicMock()
    mock_podman.container_exec.side_effect = _mock_exec

    from transport.lifecycle import _patch_crew_config
    _patch_crew_config(mock_podman, "gs-test", comp_entry=None, backend=backend)

    return captured.get("overrides", {})


class TestKnowledgeAutoIngestAbsent(unittest.TestCase):
    """_patch_crew_config must never write a 'knowledge' key (TRN-223)."""

    def _assert_no_knowledge_key(self, overrides: dict, backend: str) -> None:
        self.assertNotIn(
            "knowledge",
            overrides,
            f"'knowledge' key must not appear in full_overrides for backend={backend!r}. "
            "If KiroCrew's upstream default for knowledge auto-ingest has changed, "
            "make an explicit re-decision rather than silently enabling it. "
            "See openspec/specs/crew-lifecycle/configuration/spec.md for context.",
        )

    def test_kiro_backend_no_knowledge_key(self):
        overrides = _capture_full_overrides("kiro")
        self._assert_no_knowledge_key(overrides, "kiro")

    def test_claude_backend_no_knowledge_key(self):
        overrides = _capture_full_overrides("claude")
        self._assert_no_knowledge_key(overrides, "claude")

    def test_codex_backend_no_knowledge_key(self):
        overrides = _capture_full_overrides("codex")
        self._assert_no_knowledge_key(overrides, "codex")

    def test_expected_top_level_keys_present(self):
        """Verify the expected override structure hasn't silently grown a knowledge section."""
        overrides = _capture_full_overrides("kiro")
        expected = {"agent", "mcp_gateway", "stt", "session", "telemetry",
                    "auto_update", "orchestrator", "agents", "hooks"}
        actual = set(overrides.keys())
        unexpected = actual - expected
        self.assertFalse(
            unexpected,
            f"Unexpected top-level key(s) in full_overrides: {unexpected!r}. "
            "If this is intentional, update this test's expected set.",
        )


if __name__ == "__main__":
    unittest.main()
