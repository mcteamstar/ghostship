"""Run inside a disposable spec-ops container with dummy key and scratch data.

TRN-396: the unpatched KiroCrew 0.14.2 pathname-based scratch seal fails with
EACCES under rootless Podman and SELinux enforcing. This checks the retained
descriptor-based override, its writable window, sibling hiding, and fail-closed
behavior when either sealing syscall fails.

Example: podman --connection ghost-academy run --rm -i --security-opt
no-new-privileges --cap-drop SYS_ADMIN --cap-drop NET_RAW -v /home/kirocrew --entrypoint python3
localhost/spec-ops:latest - < tests/integration/test_codex_sandbox.py
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import textwrap

def main():
    from kiro_crew.sandbox_wrap import wrap_argv

    key = Path.home() / '.kiro/crew/token_signing.key'
    scratch = key.parent / 'scratch'
    if key.exists() or scratch.exists():
        raise RuntimeError('Use a disposable container without an existing signing key or scratch directory')
    private = scratch / 'private'
    private.mkdir(parents=True, mode=0o700)
    sibling = scratch / 'sibling'
    sibling.mkdir(mode=0o700)
    (sibling / 'dummy').write_text('dummy-sibling-data')
    key.write_text('dummy-test-key')
    child = textwrap.dedent('''
    from pathlib import Path
    import os, errno
    key = Path.home() / '.kiro/crew/token_signing.key'
    for operation in (lambda: key.read_text(), lambda: os.chmod(key, 0o600), lambda: key.write_text('changed')):
        try:
            operation()
        except OSError as error:
            assert error.errno in (errno.EACCES, errno.EPERM, errno.EROFS), error
        else:
            raise AssertionError('Signing-key mask was readable or writable')
    scratch = key.parent / 'scratch'
    assert not (scratch / 'sibling').exists(), 'Sibling scratch was visible'
    try:
        (scratch / 'outside-window').write_text('unexpected write')
    except OSError as error:
        assert error.errno == errno.EROFS, error
    else:
        raise AssertionError('Scratch mask was writable')
    (scratch / 'private' / 'result').write_text('private write succeeded')
    print('SIGNING_KEY_AND_SCRATCH_ISOLATED')
    ''')
    cleanup = None
    try:
        argv, cleanup = wrap_argv(
            [sys.executable, '-c', child],
            mode='auto',
            extra_hidden_dirs=(str(scratch),),
            extra_private_dirs=(str(private),),
        )
        result = subprocess.run(argv, capture_output=True, text=True, timeout=20)
        assert result.returncode == 0, result.stderr
        assert 'SIGNING_KEY_AND_SCRATCH_ISOLATED' in result.stdout, result.stdout
        assert key.read_text() == 'dummy-test-key', 'Original signing key changed'
        assert (sibling / 'dummy').read_text() == 'dummy-sibling-data'
        assert (private / 'result').read_text() == 'private write succeeded'
        codex = shutil.which('codex')
        if os.environ.get('REQUIRE_CODEX_SANDBOX_TEST') == '1':
            assert codex, 'Required Codex CLI is missing from the crew image'
        if codex:
            codex_argv, codex_cleanup = wrap_argv(
                [codex, '--version'],
                mode='auto',
                extra_hidden_dirs=(str(scratch),),
                extra_private_dirs=(str(private),),
            )
            try:
                codex_result = subprocess.run(
                    codex_argv, capture_output=True, text=True, timeout=20
                )
                assert codex_result.returncode == 0, codex_result.stderr
                assert 'codex-cli' in codex_result.stdout, codex_result.stdout
            finally:
                if codex_cleanup:
                    Path(codex_cleanup).unlink(missing_ok=True)
        # A missing/denied sealing syscall must refuse to launch the child.
        assert cleanup, 'Expected namespace launcher file'
        launcher = Path(cleanup)
        source = launcher.read_text()
        assert 'O_PATH | os.O_NOFOLLOW | os.O_DIRECTORY' in source
        assert '_dir_stat.st_dev, _dir_stat.st_ino' in source
        assert '_verify_masked_name(launch, name, _mask_id, _name)' in source
        for descriptor, error_message in (
            ('_seal_fd', 'sealing unreadable mask'),
            ('_dir_seal_fd', 'sealing masked directory'),
        ):
            syscall = f'442, {descriptor}'
            assert source.count(syscall) == 1
            launcher.write_text(source.replace(syscall, f'-1, {descriptor}', 1))
            failed = subprocess.run(argv, capture_output=True, text=True, timeout=20)
            assert failed.returncode != 0, 'Sealing syscall failure was ignored'
            assert error_message in failed.stderr, failed.stderr
            assert 'mount_setattr failed' in failed.stderr, failed.stderr
            assert 'SIGNING_KEY_AND_SCRATCH_ISOLATED' not in failed.stdout
            assert key.read_text() == 'dummy-test-key'
        print('Sandbox isolation and fail-closed sealing verified')
    finally:
        if cleanup:
            Path(cleanup).unlink(missing_ok=True)
        key.unlink(missing_ok=True)
        shutil.rmtree(scratch)


if __name__ == "__main__":
    main()
