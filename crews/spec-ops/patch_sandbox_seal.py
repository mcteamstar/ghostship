"""Seal KiroCrew's signing-key and scratch masks on rootless Linux.

The legacy remount by path can fail with EACCES on the signing-key stand-in
(TRN-312) and on the scratch mask under rootless Podman with SELinux enforcing.
KiroCrew 0.14.2's scratch seal is unchanged from 0.14.1 and still hits this
failure (TRN-396). mount_setattr through O_PATH sets only read-only, retaining
every other mount restriction. The build checks both upstream blocks exactly
so a base-image update cannot skip either seal. Remove each override only when
the base image carries an equivalent fix that passes Ghostship's policy test.
"""
from importlib.util import find_spec
from pathlib import Path

ORIGINAL = '''                _mount_or_die(
                    launch,
                    _path_bytes(f),
                    _path_bytes(f),
                    _MS_REMOUNT | _MS_BIND | _MS_RDONLY | _locked_mount_flags(_path_bytes(f)),
                    "sealing unreadable mask %s" % f,
                )'''
REPLACEMENT = '''                # TRN-312: seal the mounted mode-000 inode by descriptor.
                # attr_set=RDONLY, attr_clr=0 preserves all existing mount flags.
                # Never fall back to leaving a writable/unsealed stand-in.
                if _plat.machine() not in ("x86_64", "aarch64"):
                    sys.exit("sandbox: BLOCKED -- unsupported mount_setattr architecture")
                _seal_fd = os.open(f, os.O_PATH | os.O_NOFOLLOW)
                try:
                    _attrs = (ctypes.c_uint64 * 4)(1, 0, 0, 0)
                    if launch.libc.syscall(
                        442, _seal_fd, b"", 0x1000,
                        ctypes.byref(_attrs), ctypes.sizeof(_attrs),
                    ) != 0:
                        sys.exit(
                            "sandbox: BLOCKED -- sealing unreadable mask %s "
                            "with mount_setattr failed: errno %d" % (f, ctypes.get_errno())
                        )
                finally:
                    os.close(_seal_fd)'''

ORIGINAL_DIRECTORY = '''    _mount_or_die(
        launch,
        name,
        name,
        _MS_REMOUNT | _MS_BIND | _MS_RDONLY | _locked_mount_flags(name),
        "sealing masked directory %s read-only" % os.fsdecode(name),
    )'''
REPLACEMENT_DIRECTORY = '''    # Seal the verified stand-in without changing its child mounts or flags.
    if _plat.machine() not in ("x86_64", "aarch64"):
        sys.exit("sandbox: BLOCKED -- unsupported mount_setattr architecture")
    _mask_id = launch.masked_names[_name.rstrip("/")]
    try:
        _dir_seal_fd = os.open(name, os.O_PATH | os.O_NOFOLLOW | os.O_DIRECTORY)
    except OSError as exc:
        sys.exit("sandbox: BLOCKED -- cannot open masked directory %s: %s" % (_name, exc))
    try:
        _dir_stat = os.fstat(_dir_seal_fd)
        if (_dir_stat.st_dev, _dir_stat.st_ino) != _mask_id:
            sys.exit("sandbox: BLOCKED -- mask identity changed before sealing %s" % _name)
        _attrs = (ctypes.c_uint64 * 4)(1, 0, 0, 0)
        if launch.libc.syscall(
            442, _dir_seal_fd, b"", 0x1000,
            ctypes.byref(_attrs), ctypes.sizeof(_attrs),
        ) != 0:
            sys.exit(
                "sandbox: BLOCKED -- sealing masked directory %s read-only "
                "with mount_setattr failed: errno %d" % (_name, ctypes.get_errno())
            )
        _verify_masked_name(launch, name, _mask_id, _name)
    finally:
        os.close(_dir_seal_fd)'''


def patch(source: str) -> str:
    if source.count(ORIGINAL) != 1:
        raise RuntimeError("KiroCrew signing-key seal changed; review TRN-312 compatibility patch")
    if source.count(ORIGINAL_DIRECTORY) != 1:
        raise RuntimeError("KiroCrew directory seal changed; review scratch compatibility patch")
    return source.replace(ORIGINAL, REPLACEMENT, 1).replace(
        ORIGINAL_DIRECTORY, REPLACEMENT_DIRECTORY, 1
    )


if __name__ == "__main__":
    spec = find_spec("kiro_crew.sandbox_launcher_parts.mask_stages")
    if spec is None or spec.origin is None:
        raise RuntimeError("KiroCrew sandbox mask module not found")
    target = Path(spec.origin)
    target.write_text(patch(target.read_text()))
