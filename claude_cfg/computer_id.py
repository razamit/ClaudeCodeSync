"""This computer's id, which names its own subfolder in a chosen history folder.

The id is the machine name the tool already records (cleaned and capped the
way notices cap it), cut shorter and reduced to lowercase ASCII letters,
digits and hyphens, then a hyphen and six random hex characters. The random
part means two computers with the same name never share a subfolder. The
character set keeps the name valid on macOS, Linux and Windows and in
OneDrive, Dropbox, iCloud and Google Drive: no ``" * : < > ? / \\ |``, no
trailing dot or space, never a reserved Windows name, and short enough to
keep the whole path well under the usual limits.

The id is made once and kept in the tool's own folder, so it stays the same
for this computer.
"""

import re
import secrets
import socket
from pathlib import Path
from typing import Callable, Optional

from claude_cfg.private_file import write_private_bytes
from claude_cfg.session_start_notice import safe_machine_name

MAX_READABLE_CHARACTERS = 24
SUFFIX_HEX_CHARACTERS = 6
MAX_FOLDER_NAME_CHARACTERS = 64
FALLBACK_READABLE_PART = "computer"

_WINDOWS_RESERVED = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{number}" for number in range(1, 10)}
    | {f"lpt{number}" for number in range(1, 10)}
)
_UNSAFE_CHARACTERS = frozenset('"*:<>?/\\|')
_ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*-[0-9a-f]{6}$")


def new_id_suffix() -> str:
    return secrets.token_hex(SUFFIX_HEX_CHARACTERS // 2)


def _readable_part(machine_name: str) -> str:
    if not machine_name.strip():
        return FALLBACK_READABLE_PART
    cleaned = safe_machine_name(machine_name).lower()
    ascii_only = "".join(c if c.isascii() and c.isalnum() else "-" for c in cleaned)
    words = [word for word in ascii_only.split("-") if word]
    readable = "-".join(words)[:MAX_READABLE_CHARACTERS].strip("-")
    return readable or FALLBACK_READABLE_PART


def make_computer_id(machine_name: str, suffix: str) -> str:
    """``amits-macbook-pro-local-3fa9c1`` from ``Amits-MacBook-Pro.local``."""
    return f"{_readable_part(machine_name)}-{suffix}"


def is_safe_folder_name(name: str) -> bool:
    """Whether ``name`` works as a folder name on every platform and sync app."""
    if not name or name in (".", "..") or len(name) > MAX_FOLDER_NAME_CHARACTERS:
        return False
    if any(c in _UNSAFE_CHARACTERS or ord(c) < 32 for c in name):
        return False
    if name.endswith((".", " ")):
        return False
    return name.split(".")[0].lower() not in _WINDOWS_RESERVED


def is_computer_id(text: str) -> bool:
    """Whether ``text`` has the shape :func:`make_computer_id` produces."""
    return bool(_ID_PATTERN.match(text)) and is_safe_folder_name(text)


class ComputerIdStore:
    """Loads this computer's id from one file, making it on first need."""

    def __init__(self, path: Path) -> None:
        self._path = path

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> Optional[str]:
        """The saved id, or None when there is none or it is not a valid id."""
        try:
            text = self._path.read_text(encoding="utf-8").strip()
        except (OSError, ValueError):
            return None
        return text if is_computer_id(text) else None

    def load_or_create(
        self,
        machine_name: Callable[[], str] = socket.gethostname,
        suffix_factory: Callable[[], str] = new_id_suffix,
    ) -> str:
        """The saved id, or a new one written now."""
        existing = self.load()
        if existing is not None:
            return existing
        new_id = make_new_computer_id(machine_name, suffix_factory)
        self.save(new_id)
        return new_id

    def save(self, computer_id: str) -> None:
        """Keep ``computer_id`` as this computer's id, replacing any other."""
        write_private_bytes(self._path, (computer_id + "\n").encode("utf-8"))


def make_new_computer_id(
    machine_name: Callable[[], str] = socket.gethostname,
    suffix_factory: Callable[[], str] = new_id_suffix,
) -> str:
    """A fresh id for this computer, not written anywhere."""
    return make_computer_id(machine_name(), suffix_factory())
