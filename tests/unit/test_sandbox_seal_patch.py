"""The temporary upstream patch must reject drift instead of skipping a seal."""
import runpy
from pathlib import Path
import pytest

patch_module = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'crews/spec-ops/patch_sandbox_seal.py'))


def test_rejects_missing_upstream_seal():
    with pytest.raises(RuntimeError, match='review TRN-312'):
        patch_module['patch']('upstream changed')


def test_rejects_duplicate_upstream_seal():
    with pytest.raises(RuntimeError, match='review TRN-312'):
        patch_module['patch'](patch_module['ORIGINAL'] * 2)


@pytest.mark.parametrize('count', [0, 2])
def test_rejects_missing_or_duplicate_directory_seal(count):
    source = patch_module['ORIGINAL'] + patch_module['ORIGINAL_DIRECTORY'] * count
    with pytest.raises(RuntimeError, match='review scratch compatibility patch'):
        patch_module['patch'](source)


def test_replaces_both_seals():
    source = patch_module['ORIGINAL'] + '\n' + patch_module['ORIGINAL_DIRECTORY']
    assert patch_module['patch'](source) == (
        patch_module['REPLACEMENT'] + '\n' + patch_module['REPLACEMENT_DIRECTORY']
    )
