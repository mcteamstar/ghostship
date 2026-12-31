# Tasks

## 1. Installer changes

- [x] 1.1 Enforce owner-only modes under `kas/` after extraction: 0600 for regular files and 0700 for directories (L3, D1).
- [x] 1.2 Add the interpreter guard before the archive is opened: refuse below Python 3.11.4 (L2, D2).
- [x] 1.3 On a mode-enforcement error, remove the partly installed `kas/` and refuse (D3).
- [x] 1.4 Update the module docstring to describe the mode and interpreter checks.

## 2. Tests

- [x] 2.1 Test that an archive member recorded as 0644 is installed as 0600.
- [x] 2.2 Test that a directory recorded as 0755 is installed as 0700.
- [x] 2.3 Test the interpreter guard by patching `sys.version_info` below the floor. Assert exit code 2 and that no files are written.
- [x] 2.4 Test the fail-closed path by patching `os.chmod` to raise. Assert that `kas/` is removed and the exit code is 2.

## 3. Verify

- [x] 3.1 Record the Python version inside a crew built from the 0.17.1 image (expected 3.12.x) in the change notes.
  Result: 3.12.16 in a crew on the dev instance. The crew `gs-py-version-check` was launched with the kiro backend from `localhost/spec-ops:latest`, whose labels read KiroCrew 0.17.1, revision `c25b9ce0`. The crew was nuked after the check.
- [x] 3.2 Run the installer inside that crew with a sample vault and confirm the resulting modes. This needs a built crew, so it waits for TRN-440 task 8.3.
  Result: the current `inject_kas_vault.py` was copied into the dev crew with `podman cp` and run on a sample bundle under `/tmp/vault-test`. Modes: `kas` 700, `kas/.vault` 700, `secrets.enc` 600. The crew's live KAS data home was not touched. Not checked: the installer inside the carrier images. The dev image still carries the earlier copy.
- [x] 3.3 Run the unit suite and `scripts/security_scan.py`.

## Notes

- Installer unit tests: 13 passed (`tests/unit/test_inject_kas_vault.py`), including the three new owner-only and interpreter tests.
- The interpreter guard and the `chmod` failure are tested in a child interpreter. The test patches `sys.version_info` and `os.chmod` there, so the parent test process is not affected.
