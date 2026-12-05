"""Bounded, header-only aggregation of retained crew sent mail.

The reader visits each of the eight Maildirs through Podman's read-only
container archive API. It does not start containers or change mailbox files.
"""

from __future__ import annotations

import email.parser
import posixpath
import re
import tarfile
from datetime import datetime, timezone
from email.utils import getaddresses
from typing import Any

try:
    from mail_subjects import (
        MAILBOXES,
        MAIL_ROOT,
        MailSubjectsUnavailable,
        _HEADER_READ_LIMIT,
        _bounded_archive_read,
        _extract,
        _is_maildir_layout_member,
        _is_maildir_message,
    )  # container: flat /app/
    from podman import ArchivePathNotFound
except ModuleNotFoundError:
    from transport.mail_subjects import (
        MAILBOXES,
        MAIL_ROOT,
        MailSubjectsUnavailable,
        _HEADER_READ_LIMIT,
        _bounded_archive_read,
        _extract,
        _is_maildir_layout_member,
        _is_maildir_message,
    )  # local dev
    from transport.podman import ArchivePathNotFound

BUCKET_COUNT = 60
WINDOW_SECONDS = BUCKET_COUNT * 60
_CREW_SENDERS = frozenset(MAILBOXES) - {"admiral"}
_MESSAGE_ID_RE = re.compile(r"<[^<>\s]+>")


def _normalise_window_end(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _delivery_timestamp(filename: str) -> float | None:
    """Return the Maildir delivery epoch prefix, if it is well formed."""
    prefix = posixpath.basename(filename).split(".", 1)[0]
    if not prefix.isascii() or not prefix.isdecimal():
        return None
    try:
        return float(int(prefix))
    except (ValueError, OverflowError):
        return None


def _crew_message_id(stream) -> str | None:
    """Return a unique, valid-ID crew message, reading headers only."""
    message = email.parser.BytesHeaderParser().parsebytes(stream.read(_HEADER_READ_LIMIT))

    from_headers = message.get_all("From", [])
    if len(from_headers) != 1:
        return None
    addresses = getaddresses([str(from_headers[0])])
    if len(addresses) != 1 or not addresses[0][1]:
        return None
    local, separator, domain = addresses[0][1].rpartition("@")
    if not separator or domain.casefold() != "localhost":
        return None
    mailbox, plus, task_id = local.partition("+")
    if (plus and not task_id) or mailbox.casefold() not in _CREW_SENDERS:
        return None

    message_ids = message.get_all("Message-ID", [])
    if len(message_ids) != 1:
        return None
    message_id = str(message_ids[0]).strip()
    if not _MESSAGE_ID_RE.fullmatch(message_id):
        return None
    return message_id


def _mailbox_messages(archive) -> list[tuple[str, float | None]]:
    try:
        tar = tarfile.open(fileobj=archive, mode="r:*")
    except (tarfile.TarError, OSError) as exc:
        raise MailSubjectsUnavailable("mailbox archive is not a readable tar") from exc

    with tar:
        try:
            members = tar.getmembers()
        except (tarfile.TarError, OSError) as exc:
            raise MailSubjectsUnavailable("mailbox archive members are unreadable") from exc

        if not any(_is_maildir_layout_member(member.name) for member in members):
            if not any(member.isreg() for member in members):
                return []
            raise MailSubjectsUnavailable("mailbox archive is not a Maildir")

        result: list[tuple[str, float | None]] = []
        for member in members:
            if not member.isreg() or not _is_maildir_message(member.name):
                continue
            with _extract(tar, member) as stream:
                message_id = _crew_message_id(stream)
            if message_id is not None:
                result.append((message_id, _delivery_timestamp(member.name)))
        return result


def _read_mailbox(podman: Any, container: str, mailbox: str) -> list[tuple[str, float | None]]:
    path = f"{MAIL_ROOT}/{mailbox}"
    try:
        archive = _bounded_archive_read(podman, container, path)
    except ArchivePathNotFound:
        return []
    with archive:
        return _mailbox_messages(archive)


def read_crew_mail_activity(
    podman: Any,
    container: str,
    *,
    window_end: datetime | None = None,
) -> dict[str, Any]:
    """Return one retained unique sent total and 60 delivery-time buckets.

    Each mailbox archive has the same 64 MiB streaming ceiling as the existing
    history reader. A missing mailbox is empty; any other incomplete read
    fails the whole crew summary so callers cannot report a partial total.
    """
    try:
        if not podman.container_exists(container):
            raise MailSubjectsUnavailable("crew container not found")
        messages: dict[str, float | None] = {}
        for mailbox in MAILBOXES:
            for message_id, timestamp in _read_mailbox(podman, container, mailbox):
                previous = messages.get(message_id)
                if message_id not in messages or (
                    timestamp is not None and (previous is None or timestamp < previous)
                ):
                    messages[message_id] = timestamp
        if not podman.container_exists(container):
            raise MailSubjectsUnavailable("crew container removed during read")
    except MailSubjectsUnavailable:
        raise
    except Exception as exc:
        raise MailSubjectsUnavailable(f"mail activity read failed: {exc}") from exc

    end = _normalise_window_end(window_end).timestamp()
    start = end - WINDOW_SECONDS
    buckets = [0] * BUCKET_COUNT
    for timestamp in messages.values():
        if timestamp is None or timestamp < start or timestamp >= end:
            continue
        index = int((timestamp - start) // 60)
        if 0 <= index < BUCKET_COUNT:
            buckets[index] += 1
    return {"retained_total": len(messages), "buckets": buckets}
