"""The KiroCrew override stays narrow and fails closed on source drift."""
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
