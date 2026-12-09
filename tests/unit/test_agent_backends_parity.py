"""Parity tests for bin/lib/agent_backends.py (mandated by
openspec/specs/installation/python-modules/spec.md §tests/unit/test_agent_backends_parity.py).

agent_backends.sh is now a one-line delegator to agent_backends.py, so this
file drives the Python module directly.  The shell shim ensures callers that
exec the shell file still reach the same logic.

Covers:
  normalise()     — whitespace, case, dedup, kiro stripping, multi-line reject
  available()     — missing dir, empty dir, populated dir
  validate()      — valid list, unknown backend, name-pattern rejection
  check_default() — kiro default, valid enabled default, invalid default
  reject_retired()— retired GA_INCLUDE_* flags
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _import():
    import bin.lib.agent_backends as _m
    return _m


def _make_toolchains(names: list[str]) -> str:
    """Create a temp toolchains dir with .sh stubs for each name."""
    d = tempfile.mkdtemp()
    for name in names:
        Path(d, f"{name}.sh").write_text(f"#!/usr/bin/env bash\necho {name}\n")
    return d


# ---------------------------------------------------------------------------
# normalise
# ---------------------------------------------------------------------------

class TestNormalise(unittest.TestCase):
    def setUp(self):
        self.m = _import()

    def test_empty_string(self):
        self.assertEqual(self.m.normalise(""), "")

    def test_kiro_only_becomes_empty(self):
        self.assertEqual(self.m.normalise("kiro"), "")

    def test_kiro_stripped_from_mixed_list(self):
        self.assertEqual(self.m.normalise("kiro,claude"), "claude")

    def test_lowercases(self):
        self.assertEqual(self.m.normalise("Claude,CODEX"), "claude,codex")

    def test_trims_whitespace(self):
        self.assertEqual(self.m.normalise(" claude , codex "), "claude,codex")

    def test_deduplicates_first_occurrence_wins(self):
        self.assertEqual(self.m.normalise("claude,claude,codex"), "claude,codex")

    def test_drops_empty_entries(self):
        self.assertEqual(self.m.normalise(",,,claude,,,"), "claude")

    def test_multiline_input_exits_nonzero(self):
        with self.assertRaises(SystemExit) as ctx:
            self.m.normalise("claude\ncodex")
        self.assertEqual(ctx.exception.code, 1)

    def test_carriage_return_exits_nonzero(self):
        with self.assertRaises(SystemExit) as ctx:
            self.m.normalise("claude\rcodex")
        self.assertEqual(ctx.exception.code, 1)


# ---------------------------------------------------------------------------
# available
# ---------------------------------------------------------------------------

class TestAvailable(unittest.TestCase):
    def setUp(self):
        self.m = _import()

    def test_missing_dir_returns_empty(self):
        self.assertEqual(self.m.available("/nonexistent/dir/abc123"), "")

    def test_empty_dir_returns_empty(self):
        d = tempfile.mkdtemp()
        self.assertEqual(self.m.available(d), "")

    def test_returns_sorted_stems(self):
        d = _make_toolchains(["codex", "claude", "mybackend"])
        result = self.m.available(d)
        self.assertEqual(result, "claude,codex,mybackend")

    def test_ignores_non_sh_files(self):
        d = tempfile.mkdtemp()
        Path(d, "claude.sh").write_text("#!/bin/bash\n")
        Path(d, "readme.txt").write_text("ignored\n")
        Path(d, "notes.md").write_text("ignored\n")
        self.assertEqual(self.m.available(d), "claude")


# ---------------------------------------------------------------------------
# validate
# ---------------------------------------------------------------------------

class TestValidate(unittest.TestCase):
    def setUp(self):
        self.m = _import()

    def test_valid_list_passes(self):
        d = _make_toolchains(["claude", "codex"])
        self.m.validate("claude,codex", d)  # must not raise

    def test_unknown_backend_exits_nonzero(self):
        d = _make_toolchains(["claude"])
        with self.assertRaises(SystemExit) as ctx:
            self.m.validate("claude,unknown-backend", d)
        self.assertEqual(ctx.exception.code, 1)

    def test_invalid_name_pattern_exits_nonzero(self):
        d = _make_toolchains([])
        with self.assertRaises(SystemExit) as ctx:
            self.m.validate("CLAUDE", d)
        self.assertEqual(ctx.exception.code, 1)

    def test_empty_list_passes(self):
        d = _make_toolchains([])
        self.m.validate("", d)  # empty list — nothing to validate


# ---------------------------------------------------------------------------
# check_default
# ---------------------------------------------------------------------------

class TestCheckDefault(unittest.TestCase):
    def setUp(self):
        self.m = _import()

    def test_kiro_always_valid(self):
        self.m.check_default("kiro", "")  # must not raise

    def test_empty_default_treated_as_kiro(self):
        self.m.check_default("", "")  # must not raise

    def test_enabled_backend_as_default_passes(self):
        self.m.check_default("claude", "claude,codex")  # must not raise

    def test_enabled_backend_case_insensitive(self):
        self.m.check_default("Claude", "claude")  # must not raise

    def test_unenabled_backend_exits_nonzero(self):
        with self.assertRaises(SystemExit) as ctx:
            self.m.check_default("claude", "")  # claude not enabled
        self.assertEqual(ctx.exception.code, 1)

    def test_nonexistent_backend_with_dir_exits_nonzero(self):
        d = _make_toolchains(["claude"])
        with self.assertRaises(SystemExit) as ctx:
            self.m.check_default("phantom", "", d)
        self.assertEqual(ctx.exception.code, 1)


# ---------------------------------------------------------------------------
# reject_retired
# ---------------------------------------------------------------------------

class TestRejectRetired(unittest.TestCase):
    def setUp(self):
        self.m = _import()

    def test_no_retired_vars_passes(self):
        self.m.reject_retired({})  # must not raise

    def test_ga_include_claude_agent_exits_nonzero(self):
        with self.assertRaises(SystemExit) as ctx:
            self.m.reject_retired({"GA_INCLUDE_CLAUDE_AGENT": "1"})
        self.assertEqual(ctx.exception.code, 1)

    def test_ga_include_codex_agent_exits_nonzero(self):
        with self.assertRaises(SystemExit) as ctx:
            self.m.reject_retired({"GA_INCLUDE_CODEX_AGENT": "true"})
        self.assertEqual(ctx.exception.code, 1)

    def test_empty_value_does_not_exit(self):
        self.m.reject_retired({"GA_INCLUDE_CLAUDE_AGENT": ""})  # empty = not set


if __name__ == "__main__":
    unittest.main()
