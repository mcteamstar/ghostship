"""The KiroCrew override stays narrow and fails closed on source drift."""
import json
import runpy
from pathlib import Path

import pytest


PATCH_PATH = Path(__file__).resolve().parents[2] / "crews/_base/admission/patch_codex_container_boundary.py"
patch_module = runpy.run_path(str(PATCH_PATH))


def test_bypasses_floor_only_for_codex_with_explicit_off_mode():
    source = patch_module["ORIGINAL"]
    patched = patch_module["patch"](source)
    assert 'if backend == "codex" and mode == "off":' in patched
    assert patched.endswith(patch_module["ORIGINAL"])


@pytest.mark.parametrize("source", ["", "changed source", patch_module["ORIGINAL"] * 2])
def test_fails_closed_when_upstream_guard_changes(source):
    with pytest.raises(RuntimeError, match="review TRN-396"):
        patch_module["patch"](source)


def test_patch_is_baked_into_shared_admission_image():
    containerfile = (PATCH_PATH.parent / "Containerfile").read_text()
    assert "COPY patch_codex_container_boundary.py" in containerfile
    assert "python3 /tmp/patch_codex_container_boundary.py" in containerfile


def test_codex_acp_mode_is_pinned_to_full_access():
    source = "\n".join((
        patch_module["ORIGINAL_PERMISSION_DOC"],
        patch_module["ORIGINAL_PERMISSION"],
        patch_module["ORIGINAL_PREFERRED_DOC"],
        patch_module["ORIGINAL_PREFERRED"],
        patch_module["ORIGINAL_LIMITATION"],
    ))
    patched = patch_module["patch_routing"](source)
    assert 'ACP_BACKEND_CODEX: ("mode", "agent-full-access")' in patched
    assert 'ACP_BACKEND_CODEX: ("mode", "read-only")' not in patched
    assert 'ACP_BACKEND_CODEX: ("mode", "external-sandbox")' not in patched
    assert "KNOWN_LIMITATIONS: tuple[KnownLimitation, ...] = ()" in patched
    assert "codex_shell_in_crew_sandbox" not in patched


FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "kirocrew-0.17.0-codex-blocks.json"
FIXTURE = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
ROUTING_KEYS = (
    "routing_permission_doc",
    "routing_permission",
    "routing_preferred_doc",
    "routing_preferred",
    "routing_limitation",
)


def test_expected_constants_match_kirocrew_0170_source():
    expected = {
        "ORIGINAL": FIXTURE["blocks"]["tool_gate_floor"],
        "ORIGINAL_PERMISSION_DOC": FIXTURE["blocks"]["routing_permission_doc"],
        "ORIGINAL_PERMISSION": FIXTURE["blocks"]["routing_permission"],
        "ORIGINAL_PREFERRED_DOC": FIXTURE["blocks"]["routing_preferred_doc"],
        "ORIGINAL_PREFERRED": FIXTURE["blocks"]["routing_preferred"],
        "ORIGINAL_LIMITATION": FIXTURE["blocks"]["routing_limitation"],
    }
    for name, text in expected.items():
        assert patch_module[name] == text, name


def test_routing_patch_applies_to_kirocrew_0170_blocks():
    source = "\n".join(FIXTURE["blocks"][key] for key in ROUTING_KEYS)
    patched = patch_module["patch_routing"](source)
    assert 'ACP_BACKEND_CODEX: ("mode", "agent-full-access")' in patched
    assert "codex_shell_in_crew_sandbox" not in patched


def test_floor_patch_applies_to_kirocrew_0170_source():
    patched = patch_module["patch"](FIXTURE["blocks"]["tool_gate_floor"])
    assert 'if backend == "codex" and mode == "off":' in patched


@pytest.mark.parametrize("key", ROUTING_KEYS)
def test_routing_patch_fails_closed_when_one_0170_block_changes(key):
    blocks = [FIXTURE["blocks"][k] for k in ROUTING_KEYS]
    index = ROUTING_KEYS.index(key)
    blocks[index] = blocks[index][:-1]
    with pytest.raises(RuntimeError, match="review TRN-396"):
        patch_module["patch_routing"]("\n".join(blocks))
