"""Telling a damaged or partly downloaded version file apart from the rest.

A history in a synced folder can hold files the sync app has not finished
downloading: a 0-byte placeholder, a file cut short, or a stand-in that is
not an archive at all. Listing never opens them. Opening one for a restore
or a comparison would otherwise end in a raw archive error, so these checks
turn every such case into one :class:`SnapshotDamagedError` that says what
to do.
"""

import io
import zipfile
import zlib

from claude_cfg.encryption import ENVELOPE_MAGIC, NONCE_BYTES, SALT_BYTES, TAG_BYTES
from claude_cfg.errors import SnapshotDamagedError

_SMALLEST_ENVELOPE = len(ENVELOPE_MAGIC) + 3 + SALT_BYTES + NONCE_BYTES + TAG_BYTES


def damaged_message(snapshot_id: int) -> str:
    """One line: what is wrong and what to do about it."""
    return (
        f"Version {snapshot_id}'s file is not fully downloaded on this computer, or it is "
        "damaged. If the history is in a synced folder, make that folder available offline "
        "in your sync app, then try again."
    )


def is_truncated_envelope(blob: bytes) -> bool:
    """Empty, or the start of an encrypted envelope too short to be whole."""
    if not blob:
        return True
    looks_encrypted = blob.startswith(ENVELOPE_MAGIC) or ENVELOPE_MAGIC.startswith(blob)
    return looks_encrypted and len(blob) < _SMALLEST_ENVELOPE


def is_readable_zip(blob: bytes) -> bool:
    """Whether ``blob`` is a whole zip archive whose members all check out."""
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            return archive.testzip() is None
    except (zipfile.BadZipFile, zlib.error, EOFError, OSError, ValueError, NotImplementedError):
        return False


def require_whole_file(snapshot_id: int, blob: bytes) -> None:
    """Raise :class:`SnapshotDamagedError` for an empty or cut-short file."""
    if is_truncated_envelope(blob):
        raise SnapshotDamagedError(damaged_message(snapshot_id))


def require_readable_zip(snapshot_id: int, blob: bytes) -> None:
    """Raise :class:`SnapshotDamagedError` when a plain file is not a whole archive."""
    if not is_readable_zip(blob):
        raise SnapshotDamagedError(damaged_message(snapshot_id))
