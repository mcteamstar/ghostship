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
  Result: 3.12.16, from `localhost/spec-ops:latest` on the dev Podman. Its labels read KiroCrew version 0.17.1 and revision `c25b9ce0`. Checked in a throwaway container, not a crew.
- [ ] 3.2 Run the installer inside that crew with a sample vault and confirm the resulting modes. This needs a built crew, so it waits for TRN-440 task 8.3.
  Open: the image on the dev Podman predates this change, so the new installer is not in it. A crew built from a rebuilt image is needed, and that run belongs with TRN-440 task 8.3.
- [x] 3.3 Run the unit suite and `scripts/security_scan.py`.

## Notes

- Installer unit tests: 13 passed (`tests/unit/test_inject_kas_vault.py`), including the three new owner-only and interpreter tests.
- The interpreter guard and the `chmod` failure are tested in a child interpreter. The test patches `sys.version_info` and `os.chmod` there, so the parent test process is not affected.
