#!/usr/bin/env python3
"""Install a KAS vault bundle into a crew's KiroCrew data home (TRN-440 section 5).

Usage:
    inject_kas_vault.py <data_home>

The base64 tar of the ``kas/`` directory is read from stdin, never argv, so the
credential does not appear in the process list (secret-delivery hardening). The
bundle replaces the crew's existing ``kas/`` directory. Only regular files and
directories under ``kas/`` are accepted; absolute paths, parent-directory
segments, links and devices are refused before anything is written.

On success prints one non-secret summary line.
"""
import base64
import binascii
import io
import os
import shutil
import sys
import tarfile


def _refuse(reason: str) -> "NoReturn":  # noqa: F821 - annotation only
    sys.stderr.write(f"inject_kas_vault: refused: {reason}\n")
    sys.exit(2)


def _check_members(members) -> None:
    for member in members:
        name = member.name
        parts = name.split("/")
        if os.path.isabs(name) or ".." in parts:
            _refuse("member escapes the bundle")
        if not (name == "kas" or name.startswith("kas/")):
            _refuse("member is outside kas/")
        if not (member.isreg() or member.isdir()):
            _refuse("member is not a regular file or directory")


def main() -> None:
    if len(sys.argv) != 2:
        _refuse("expected one argument: the data home")
    data_home = sys.argv[1]
    try:
        raw = sys.stdin.buffer.read().strip()
        tar_bytes = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        _refuse("payload is not base64")
    if not tar_bytes:
        _refuse("payload is empty")
    try:
        archive = tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:*")
    except tarfile.TarError:
        _refuse("payload is not a tar archive")
    with archive:
        members = archive.getmembers()
        if not members:
            _refuse("archive is empty")
        _check_members(members)
        os.makedirs(data_home, exist_ok=True)
        target = os.path.join(data_home, "kas")
        if os.path.lexists(target):
            if os.path.isdir(target) and not os.path.islink(target):
                shutil.rmtree(target)
            else:
                os.unlink(target)
        archive.extractall(data_home, members=members, filter="data")
    files = sum(1 for m in members if m.isreg())
    print(f"KAS vault installed: {files} file(s) under {data_home}/kas")


if __name__ == "__main__":
    main()
