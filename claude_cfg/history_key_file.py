"""The random key that encrypts a chosen history folder.

The tool makes the key itself (32 random bytes, base64url) and keeps it in a
file in its own folder, owner-only. The key text is used as the passphrase
of the existing encryption (:mod:`claude_cfg.encryption`), so there is one
cipher path. It is never printed, logged, put in an error message, or passed
as an argument or environment variable: every error here names the file and
what is wrong with it, never its contents. A second computer gets the key
when the user gives the path of a copy of the file.

File format::

    claude-cfg history key v1
    <43 base64url characters>

A file holding only the key line (pasted from a password manager) is
accepted too.
"""

import base64
import binascii
import os
import re
import secrets
from pathlib import Path

from claude_cfg.errors import KeyFileError
from claude_cfg.private_file import PRIVATE_FILE_MODE, make_private_dirs

KEY_FILE_HEADER = "claude-cfg history key v1"
KEY_BYTES = 32
MAX_KEY_FILE_BYTES = 4096
_KEY_PATTERN = re.compile(r"^[A-Za-z0-9_-]{43}=?$")
_GROUP_AND_OTHER_BITS = 0o077


def _new_key_text() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(KEY_BYTES)).decode("ascii").rstrip("=")


def _permission_bits(path: Path) -> int:
    """The file's permission bits. Tests replace this."""
    return os.stat(path).st_mode & 0o777


def _change_mode(path: Path, mode: int) -> None:
    """``os.chmod``. Tests replace this."""
    os.chmod(path, mode)


def make_owner_only(path: Path) -> None:
    """On POSIX, tighten a key file that other accounts could read to 0600
    before it is used, and refuse it when that does not work. A missing
    file is left for :func:`read_key` to report. Windows is left as it is."""
    if os.name == "nt":
        return
    try:
        if not _permission_bits(path) & _GROUP_AND_OTHER_BITS:
            return
        _change_mode(path, PRIVATE_FILE_MODE)
        still_open = bool(_permission_bits(path) & _GROUP_AND_OTHER_BITS)
    except FileNotFoundError:
        return
    except OSError:
        still_open = True
    if still_open:
        raise KeyFileError(
            f"The key file {path} can be read by other accounts on this computer and could "
            "not be made owner-only, so it was not used."
        )


def _require_owner_only(path: Path) -> None:
    """On POSIX, refuse a key file that others could read. Windows relies on
    per-user profile permissions and has no mode bits to check."""
    if os.name == "nt":
        return
    if _permission_bits(path) & _GROUP_AND_OTHER_BITS:
        raise KeyFileError(
            f"The key file {path} could not be written with owner-only permissions, "
            "so it was removed and nothing was changed."
        )


def _write_exclusive(path: Path, content: bytes) -> None:
    """Create ``path`` owner-only from the start; never replace a file."""
    make_private_dirs(path.parent)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, PRIVATE_FILE_MODE)
    except FileExistsError:
        raise KeyFileError(f"A key file already exists at {path}; it was left as it is.") from None
    except OSError as error:
        raise KeyFileError(f"The key file {path} could not be created ({type(error).__name__}).") from None
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
        _require_owner_only(path)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _file_text(key_text: str) -> bytes:
    return f"{KEY_FILE_HEADER}\n{key_text}\n".encode("ascii")


def write_new_key_file(path: Path) -> None:
    """Make a new random key and write it to ``path``, owner-only.

    Refuses when ``path`` exists, so a key that protects saved versions is
    never replaced, and removes the file again if it is not owner-only.
    """
    _write_exclusive(path, _file_text(_new_key_text()))


def _key_lines(path: Path) -> list:
    try:
        if path.stat().st_size > MAX_KEY_FILE_BYTES:
            raise KeyFileError(f"The file {path} is too large to be a history key file.")
        text = path.read_text(encoding="ascii")
    except FileNotFoundError:
        raise KeyFileError(f"The key file {path} does not exist.") from None
    except (OSError, ValueError) as error:
        raise KeyFileError(f"The key file {path} cannot be read ({type(error).__name__}).") from None
    return [line.strip() for line in text.splitlines() if line.strip()]


def read_key(path: Path) -> str:
    """The key text in ``path``. Errors name the file, never its contents."""
    lines = _key_lines(path)
    if len(lines) == 2 and lines[0] == KEY_FILE_HEADER:
        candidate = lines[1]
    elif len(lines) == 1:
        candidate = lines[0]
    else:
        candidate = ""
    if not _is_key_text(candidate):
        raise KeyFileError(f"The file {path} is not a history key file made by this tool.")
    return candidate.rstrip("=")


def read_private_key(path: Path) -> str:
    """The key text in the tool's own key file, after making it owner-only."""
    make_owner_only(path)
    return read_key(path)


def _is_key_text(candidate: str) -> bool:
    if not _KEY_PATTERN.match(candidate):
        return False
    try:
        decoded = base64.urlsafe_b64decode(candidate.rstrip("=") + "=")
    except (binascii.Error, ValueError):
        return False
    return len(decoded) == KEY_BYTES


def install_key_copy(source: Path, destination: Path) -> None:
    """Put the key from ``source`` (a copy the user gave) at ``destination``.

    Nothing happens when ``destination`` already holds the same key. A
    different key there is refused, since versions may depend on it.
    """
    key_text = read_key(source)
    if destination.exists():
        if read_private_key(destination) != key_text:
            raise KeyFileError(
                f"A different key file is already set up on this computer at {destination}. "
                "Nothing was changed. Move that file away only if no history uses it."
            )
        return
    _write_exclusive(destination, _file_text(key_text))
