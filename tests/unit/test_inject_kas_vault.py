"""The KAS vault installer used inside crew containers (TRN-440 section 5)."""
import base64
import io
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "transport" / "container_scripts" / "inject_kas_vault.py"


def _bundle(entries):
    """Base64 tar of *entries*: (name, bytes-or-None-for-dir, type) tuples."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        for name, data, kind in entries:
            info = tarfile.TarInfo(name)
            if kind == "dir":
                info.type = tarfile.DIRTYPE
                tf.addfile(info)
            elif kind == "symlink":
                info.type = tarfile.SYMTYPE
                info.linkname = "/etc/passwd"
                tf.addfile(info)
            else:
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
    return base64.b64encode(buf.getvalue())


def _run(data_home, stdin, args=None):
    return subprocess.run(
        [sys.executable, str(SCRIPT), data_home] if args is None else [sys.executable, str(SCRIPT)] + args,
        input=stdin, capture_output=True,
    )


class TestInstall(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "crew")

    def tearDown(self):
        self.tmp.cleanup()

    def test_installs_the_vault_under_kas(self):
        payload = _bundle([
            ("kas", None, "dir"),
            ("kas/.vault", None, "dir"),
            ("kas/.vault/secrets.enc", b"cipher", "file"),
            ("kas/.vault/.vault_key", b"key", "file"),
        ])
        proc = _run(self.home, payload)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(b"KAS vault installed", proc.stdout)
        self.assertEqual(Path(self.home, "kas/.vault/secrets.enc").read_bytes(), b"cipher")
        self.assertNotIn(b"cipher", proc.stdout)  # the summary never carries the credential

    def test_replaces_an_existing_vault(self):
        os.makedirs(os.path.join(self.home, "kas"))
        Path(self.home, "kas", "stale.txt").write_text("old")
        payload = _bundle([("kas", None, "dir"), ("kas/new.txt", b"new", "file")])
        self.assertEqual(_run(self.home, payload).returncode, 0)
        self.assertFalse(Path(self.home, "kas", "stale.txt").exists())
        self.assertEqual(Path(self.home, "kas", "new.txt").read_bytes(), b"new")


def _bundle_with_modes(entries):
    """Base64 tar of (name, data-or-None, kind, mode) tuples, with the modes recorded in the archive."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        for name, data, kind, mode in entries:
            info = tarfile.TarInfo(name)
            info.mode = mode
            if kind == "dir":
                info.type = tarfile.DIRTYPE
                tf.addfile(info)
            else:
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
    return base64.b64encode(buf.getvalue())


_WRAPPER = (
    "import runpy, sys\n"
    "{prelude}\n"
    "sys.argv = [{script!r}] + sys.argv[1:]\n"
    "runpy.run_path({script!r}, run_name='__main__')\n"
)

_OLD_INTERPRETER = 'sys.version_info = (3, 11, 3, "final", 0)'
_FAILING_CHMOD = (
    "import os\n"
    "_real_chmod = os.chmod\n"
    "def _chmod(path, mode, *args, **kwargs):\n"
    "    if mode in (0o600, 0o700):\n"
    "        raise PermissionError('denied by test')\n"
    "    return _real_chmod(path, mode, *args, **kwargs)\n"
    "os.chmod = _chmod"
)


def _run_with_prelude(prelude, data_home, stdin):
    code = _WRAPPER.format(prelude=prelude, script=str(SCRIPT))
    return subprocess.run([sys.executable, "-c", code, data_home], input=stdin, capture_output=True)


class TestOwnerOnlyModes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "crew")
        self.payload = _bundle_with_modes([
            ("kas", None, "dir", 0o755),
            ("kas/.vault", None, "dir", 0o755),
            ("kas/.vault/secrets.enc", b"cipher", "file", 0o644),
        ])

    def tearDown(self):
        self.tmp.cleanup()

    def _mode(self, *parts):
        return os.stat(os.path.join(self.home, *parts)).st_mode & 0o777

    def test_archive_mode_is_overridden_for_files_and_directories(self):
        proc = _run(self.home, self.payload)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self._mode("kas", ".vault", "secrets.enc"), 0o600)
        self.assertEqual(self._mode("kas", ".vault"), 0o700)
        self.assertEqual(self._mode("kas"), 0o700)

    def test_a_mode_failure_removes_the_partly_installed_vault(self):
        proc = _run_with_prelude(_FAILING_CHMOD, self.home, self.payload)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn(b"owner-only", proc.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.home, "kas")))

    def test_an_old_interpreter_refuses_before_writing(self):
        proc = _run_with_prelude(_OLD_INTERPRETER, self.home, self.payload)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn(b"3.11.4", proc.stderr)
        self.assertFalse(os.path.exists(self.home))


class TestRefusals(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "crew")

    def tearDown(self):
        self.tmp.cleanup()

    def _refused(self, payload):
        proc = _run(self.home, payload)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.home, "kas")))
        return proc

    def test_rejects_non_base64(self):
        self._refused(b"!!! not base64 !!!")

    def test_rejects_non_tar_payload(self):
        self._refused(base64.b64encode(b"just some text"))

    def test_rejects_absolute_member(self):
        self._refused(_bundle([("/etc/passwd", b"x", "file")]))

    def test_rejects_parent_directory_segment(self):
        self._refused(_bundle([("kas/../escape.txt", b"x", "file")]))

    def test_rejects_member_outside_kas(self):
        self._refused(_bundle([("config.json", b"{}", "file")]))

    def test_rejects_symlink(self):
        self._refused(_bundle([("kas/link", None, "symlink")]))

    def test_rejects_empty_payload(self):
        self._refused(b"")

    def test_requires_one_argument(self):
        proc = _run(self.home, b"", args=[])
        self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
