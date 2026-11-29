"""Reading a history other than this computer's own, given with ``--from``.

That is another computer's subfolder of a chosen folder, or a history found
at the top of a folder, as ``folder scan`` lists them. It is only ever read:
the provider refuses writes, nothing is created, and no key is asked for
unless an encrypted version is opened, in which case the key comes from the
``--key-file`` the user gave.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from claude_cfg.encryption import DeferredPassphraseCipher, SnapshotCipher
from claude_cfg.errors import HistoryFolderError, KeyFileError
from claude_cfg.history_folder import expand_home, local_history_path, resolve_existing_folder
from claude_cfg.history_key_file import read_key
from claude_cfg.history_scan import holds_history
from claude_cfg.program_name import command_hint, uses_slash_commands
from claude_cfg.providers.read_only_local import ReadOnlyLocalProvider
from claude_cfg.snapshot_store import SnapshotStore


def scan_hint() -> str:
    """How to see the histories in a folder, for the name the user types."""
    if uses_slash_commands():
        return f"To see the histories in a folder, type {command_hint('folder scan')}."
    return f"To see the histories in a folder, run `{command_hint('folder scan <folder>')}`."


def missing_key_message(folder: Path) -> str:
    return (
        f"The versions in {folder} are encrypted. Give a copy of the key file from the "
        "computer that saved them with --key-file."
    )


class _MissingKeyCipher:
    """Stands in when no key file was given: opening an encrypted version
    says which option is missing instead of asking for a passphrase."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def encrypt(self, plaintext: bytes) -> bytes:
        raise HistoryFolderError(f"{self._folder} is read here and is never written to.")

    def decrypt(self, envelope: bytes) -> bytes:
        raise KeyFileError(missing_key_message(self._folder))


@dataclass(frozen=True)
class OtherHistory:
    """A history folder to read from, and the key file for it, if any."""

    path: Path
    key_file: Optional[Path] = None

    @classmethod
    def from_options(cls, raw_from: str, raw_key_file: Optional[str]) -> "OtherHistory":
        """Checks both paths now, so a mistyped one fails before anything runs."""
        folder = resolve_existing_folder(raw_from)
        if not holds_history(folder):
            raise HistoryFolderError(
                f"No history found at {folder}: it has no snapshots folder. {scan_hint()}"
            )
        key_file = None
        if raw_key_file is not None:
            key_file = expand_home(raw_key_file)
            if not key_file.is_absolute():
                raise KeyFileError(f"--key-file needs the file's full path, not {raw_key_file}.")
            read_key(key_file)  # fails now on a missing or wrong file; the key is not kept
        return cls(folder, key_file)

    def is_history_of(self, cfg: dict) -> bool:
        """Whether this is the history ``cfg`` already saves to."""
        own = local_history_path(cfg)
        return own is not None and own.is_dir() and own.resolve() == self.path

    def provider(self) -> ReadOnlyLocalProvider:
        return ReadOnlyLocalProvider(self.path)

    def _cipher(self) -> SnapshotCipher:
        if self.key_file is None:
            return _MissingKeyCipher(self.path)
        key_file = self.key_file
        return DeferredPassphraseCipher(lambda: read_key(key_file))

    def store(self, allow_plain: bool = False) -> SnapshotStore:
        """A store that only reads. With a key file given, a plain version is
        refused unless ``allow_plain``, as on a machine with encryption on."""
        return SnapshotStore(
            self.provider(),
            read_cipher=self._cipher(),
            refuse_plain=self.key_file is not None and not allow_plain,
        )
