"""The encryption answer for a history folder, and the key file behind it.

There are three answers, each given as an option so nothing prompts:
encrypt with a key the tool makes (or the one it already made), do not
encrypt, or use a key file the user copied from another computer. The key
always ends up in one file in the tool's own folder, owner-only, which the
config names; it is never written into the chosen folder.
"""

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

from claude_cfg.errors import KeyFileError
from claude_cfg.history_folder import expand_home, is_same_or_inside
from claude_cfg.history_key_file import install_key_copy, read_key, read_private_key, write_new_key_file


class FolderEncryptionMode(str, Enum):
    ENCRYPT = "encrypt"
    PLAIN = "plain"
    KEY_FILE = "key_file"


CHOICE_REQUIRED_MESSAGE = "Choose one of --encrypt, --no-encrypt or --key-file <file>."


@dataclass(frozen=True)
class FolderEncryptionChoice:
    mode: FolderEncryptionMode
    key_file: Optional[Path] = None

    @property
    def encrypts(self) -> bool:
        return self.mode is not FolderEncryptionMode.PLAIN

    @classmethod
    def from_options(
        cls,
        encrypt: bool,
        no_encrypt: bool,
        key_file: Optional[str],
        default: Optional[FolderEncryptionMode] = None,
    ) -> "FolderEncryptionChoice":
        """The one answer the options give. ValueError when they give none
        (and there is no default) or more than one."""
        given = [encrypt, no_encrypt, key_file is not None].count(True)
        if given > 1 or (given == 0 and default is None):
            raise ValueError(CHOICE_REQUIRED_MESSAGE)
        if key_file is not None:
            return cls(FolderEncryptionMode.KEY_FILE, _key_file_path(key_file))
        if encrypt:
            return cls(FolderEncryptionMode.ENCRYPT)
        return cls(FolderEncryptionMode.PLAIN if no_encrypt else default)


def _key_file_path(raw: str) -> Path:
    path = expand_home(raw)
    if not path.is_absolute():
        raise ValueError(f"--key-file needs the file's full path, not {raw}.")
    return path


@dataclass(frozen=True)
class PreparedKey:
    """The key file the config will name, and whether it was made just now."""

    key_file: Optional[Path] = None
    created: bool = False
    key_text: Optional[str] = field(default=None, repr=False)
    # The copy the user gave with --key-file, when the key came from one.
    copied_from: Optional[Path] = None


class HistoryKeySetup:
    """Makes, reuses or installs the key file at ``tool_key_path``."""

    def __init__(self, tool_key_path: Path) -> None:
        self._tool_key_path = tool_key_path

    @property
    def tool_key_path(self) -> Path:
        return self._tool_key_path

    def already_satisfies(self, choice: FolderEncryptionChoice) -> bool:
        """Whether the key file in place already gives what ``choice`` asks for."""
        if not choice.encrypts:
            return True
        try:
            installed = read_key(self._tool_key_path)
            return choice.mode is FolderEncryptionMode.ENCRYPT or read_key(choice.key_file) == installed
        except KeyFileError:
            return False

    def prepare(self, choice: FolderEncryptionChoice, chosen_folder: Optional[Path]) -> PreparedKey:
        """The key for ``choice``. Refuses before writing anything when the
        key file cannot be written owner-only or would clash with another."""
        if choice.mode is FolderEncryptionMode.PLAIN:
            return PreparedKey()
        existed = self._tool_key_path.exists()
        if choice.mode is FolderEncryptionMode.KEY_FILE:
            self._refuse_key_inside(choice.key_file, chosen_folder)
            install_key_copy(choice.key_file, self._tool_key_path)
        elif not existed:
            write_new_key_file(self._tool_key_path)
        copied_from = choice.key_file if choice.mode is FolderEncryptionMode.KEY_FILE else None
        return PreparedKey(self._tool_key_path, not existed, read_private_key(self._tool_key_path), copied_from)

    @staticmethod
    def _refuse_key_inside(key_file: Path, chosen_folder: Optional[Path]) -> None:
        if chosen_folder is not None and is_same_or_inside(key_file.resolve(), chosen_folder):
            raise KeyFileError(
                f"The key file {key_file} is inside the history folder, where it would be synced "
                "next to the versions it protects. Move it out of that folder (keep a copy in a "
                "password manager) and give its new path. Nothing was changed."
            )
