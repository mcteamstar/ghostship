"""Unit tests for bounded retained crew mail activity aggregation."""

from __future__ import annotations

import io
import tarfile
import unittest
from datetime import datetime, timezone

from unittest.mock import patch

from transport.mail_activity import read_crew_mail_activity
from transport.mail_subjects import MailSubjectsUnavailable
from transport.podman import ArchivePathNotFound


def _message(message_id: str, sender: str = "ghost+task-1@localhost", body: str = "private") -> bytes:
    return (
        f"From: Ghost <{sender}>\nMessage-ID: <{message_id}>\n"
        f"Subject: hidden subject\n\n{body}\n"
    ).encode()


def _maildir_tar(mailbox: str, files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for directory in (mailbox, f"{mailbox}/new", f"{mailbox}/cur"):
            member = tarfile.TarInfo(directory)
            member.type = tarfile.DIRTYPE
            archive.addfile(member)
        for path, data in files.items():
            member = tarfile.TarInfo(f"{mailbox}/{path}")
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    return buffer.getvalue()


class _Archive:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.closed = False

    def iter_bytes(self, chunk_size: int = 65536):
        for offset in range(0, len(self.data), chunk_size):
            yield self.data[offset : offset + chunk_size]

    def close(self) -> None:
        self.closed = True


class _Podman:
    def __init__(
        self,
        archives: dict[str, bytes],
        *,
        archive_errors: dict[str, Exception] | None = None,
        exists: tuple[bool, ...] = (True,),
    ) -> None:
        self.archives = archives
        self.archive_errors = archive_errors or {}
        self.exists = list(exists)
        self.calls: list[tuple] = []

    def container_exists(self, container: str) -> bool:
        self.calls.append(("exists", container))
        return self.exists.pop(0) if len(self.exists) > 1 else self.exists[0]

    def container_archive_get(self, container: str, path: str):
        self.calls.append(("archive", container, path))
        if path in self.archive_errors:
            raise self.archive_errors[path]
        if path not in self.archives:
            raise ArchivePathNotFound(path)
        return _Archive(self.archives[path])


class TestReadCrewMailActivity(unittest.TestCase):
    def test_counts_unique_headers_and_buckets_by_maildir_delivery_time(self):
        end = datetime(2026, 1, 1, 13, 0, 0, tzinfo=timezone.utc)
        start = int(end.timestamp()) - 3600
        before_end = int(end.timestamp()) - 1
        archives = {
            "/var/mail/ghost": _maildir_tar("ghost", {
                f"new/{start}.1.first.host": _message("first"),
                f"new/{before_end}.1.last.host": _message("last"),
                f"new/{int(end.timestamp())}.1.outside.host": _message("outside"),
                f"new/{start - 1}.1.old.host": _message("old"),
            }),
            "/var/mail/spectre": _maildir_tar("spectre", {
                f"cur/{start + 20}.1.copy.host:2,S": _message("first"),
            }),
        }
        podman = _Podman(archives)

        result = read_crew_mail_activity(podman, "gs-alpha", window_end=end)

        self.assertEqual(result["retained_total"], 4)
        self.assertEqual(len(result["buckets"]), 60)
        self.assertEqual(result["buckets"][0], 1)
        self.assertEqual(result["buckets"][59], 1)
        self.assertEqual(sum(result["buckets"]), 2)
        self.assertEqual(len([call for call in podman.calls if call[0] == "archive"]), 8)
        self.assertEqual(podman.calls[0], ("exists", "gs-alpha"))
        self.assertEqual(podman.calls[-1], ("exists", "gs-alpha"))
        self.assertNotIn("hidden subject", str(result))
        self.assertNotIn("private", str(result))

    def test_excludes_admiral_external_and_malformed_metadata(self):
        now = datetime(2026, 1, 1, 13, 0, 0, tzinfo=timezone.utc)
        timestamp = int(now.timestamp()) - 30
        archives = {
            "/var/mail/ghost": _maildir_tar("ghost", {
                f"new/{timestamp}.1.valid.host": _message("valid"),
                f"new/{timestamp + 1}.1.admiral.host": _message("admiral", "admiral@localhost"),
                f"new/{timestamp + 2}.1.external.host": _message("external", "ghost@example.com"),
                f"new/{timestamp + 3}.1.bad-id.host": b"From: ghost@localhost\nMessage-ID: broken\n\nbody",
                f"new/{timestamp + 4}.1.no-id.host": b"From: ghost@localhost\nSubject: no id\n\nbody",
                f"new/{timestamp + 5}.1.multiple-from.host": (
                    b"From: ghost@localhost, outsider@localhost\n"
                    b"Message-ID: <multiple@localhost>\n\nbody"
                ),
                f"new/not-an-epoch.1.bad-time.host": _message("bad-time"),
            }),
        }

        result = read_crew_mail_activity(_Podman(archives), "gs-alpha", window_end=now)

        self.assertEqual(result["retained_total"], 2)
        self.assertEqual(sum(result["buckets"]), 1)

    def test_missing_mailboxes_are_empty(self):
        result = read_crew_mail_activity(_Podman({}), "gs-alpha")

        self.assertEqual(result, {"retained_total": 0, "buckets": [0] * 60})

    def test_stopped_crew_uses_only_read_only_archive_calls(self):
        podman = _Podman({})

        result = read_crew_mail_activity(podman, "gs-asleep")

        self.assertEqual(result["retained_total"], 0)
        self.assertEqual(podman.calls[0], ("exists", "gs-asleep"))
        self.assertEqual(podman.calls[-1], ("exists", "gs-asleep"))
        self.assertTrue(all(call[0] in {"exists", "archive"} for call in podman.calls))

    def test_container_removed_during_read_is_unavailable(self):
        podman = _Podman({}, exists=(True, False))

        with self.assertRaises(MailSubjectsUnavailable):
            read_crew_mail_activity(podman, "gs-removed")

    def test_archive_read_failure_fails_the_complete_crew_summary(self):
        podman = _Podman({}, archive_errors={"/var/mail/captain": OSError("read failed")})

        with self.assertRaises(MailSubjectsUnavailable):
            read_crew_mail_activity(podman, "gs-alpha")

    def test_archive_limit_fails_without_returning_partial_counts(self):
        podman = _Podman({"/var/mail/ghost": b"x" * 20})

        with patch("transport.mail_subjects._ARCHIVE_READ_LIMIT", 10):
            with self.assertRaises(MailSubjectsUnavailable):
                read_crew_mail_activity(podman, "gs-alpha")
        self.assertFalse(any(call[0] == "archive" and call[2] == "/var/mail/spectre" for call in podman.calls))


if __name__ == "__main__":
    unittest.main()
