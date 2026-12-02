"""Reading a history other than this computer's own, given with ``--from``.

That is another computer's subfolder of a chosen folder, or a history found
at the top of a folder, as ``folder scan`` lists them. It is only ever read:
the provider refuses writes, nothing is created, and no key is asked for
unless an encrypted version is opened, in which case the key comes from the
``--key-file`` the user gave.

A history that holds encrypted versions refuses a plain one unless
``--allow-plain`` is given, with or without a key file: anyone who can write
to a shared folder can drop a plain version there, and nothing would show
that it did not come from the computer that saved the others.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from claude_cfg.encryption import ENVELOPE_MAGIC, DeferredPassphraseCipher, SnapshotCipher, is_encrypted
from claude_cfg.errors import HistoryFolderError, KeyFileError, SnapshotDamagedError, SnapshotDecryptionError
from claude_cfg.errors import SnapshotIntegrityError
from claude_cfg.history_folder import expand_home, local_history_path, resolve_existing_folder
from claude_cfg.history_key_file import read_key
from claude_cfg.history_scan import holds_history
from claude_cfg.program_name import command_hint, uses_slash_commands
from claude_cfg.providers.read_only_local import ReadOnlyLocalProvider
from claude_cfg.snapshot_index import SnapshotIndexManager
from claude_cfg.snapshot_keys import ENCRYPTED_EXTENSION
from claude_cfg.snapshot_store import ReadRefusals, SnapshotStore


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


def plain_version_refused_message(snapshot_id: int) -> str:
    return (
        f"Version {snapshot_id} in that history is not encrypted although other versions there "
        "are, so it was refused. If that computer saved without encryption at some time, run "
        "the command again with --allow-plain."
    )


def wrong_key_file_message(snapshot_id: int) -> str:
    return (
        f"This key file does not open version {snapshot_id} of that history. It is probably not "
        "the key file of the computer that saved it, or the version's file is damaged."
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

    def holds_encrypted_versions(self) -> bool:
        """Whether any version in the history is encrypted: named so, or
        starting with the envelope, since anyone who can write to a shared
        folder can rename a file. The names are checked first, so files are
        opened (which in a streaming sync folder can download them) only
        when no name says encrypted."""
        parsed = SnapshotIndexManager(self.provider()).list_parsed_keys()
        if any(item.key.endswith(ENCRYPTED_EXTENSION) for item in parsed):
            return True
        return any(_starts_with_envelope(self.path / item.key) for item in parsed)

    def store(self, allow_plain: bool = False) -> SnapshotStore:
        """A store that only reads. Unless ``allow_plain``, a plain version is
        refused when the history holds encrypted versions, and, as before,
        when a key file was given."""
        has_encrypted = self.holds_encrypted_versions()
        return SnapshotStore(
            self.provider(),
            read_cipher=self._cipher(),
            refuse_plain=not allow_plain and (has_encrypted or self.key_file is not None),
            refusals=ReadRefusals(
                plain_version=plain_version_refused_message if has_encrypted else None,
                wrong_key=wrong_key_file_message if self.key_file is not None else None,
            ),
        )

    def check_key_file(self) -> None:
        """With a key file given, open the newest encrypted version it can,
        so a wrong key file is caught before a version is picked. A version
        that cannot be read, is not downloaded yet or is damaged is passed
        over for the next newest. One that does not decrypt is too, since a
        file half downloaded fails the same way; the first such failure is
        raised only when no version opens. With none readable, there is
        nothing to check the key file against."""
        if self.key_file is None:
            return
        store = self.store(allow_plain=True)
        first_failure: Optional[SnapshotDecryptionError] = None
        for entry in reversed(store.list_entries()):
            if not (entry.encrypted or entry.key.endswith(ENCRYPTED_EXTENSION)):
                continue
            try:
                store.fetch(entry)
            except (SnapshotDamagedError, SnapshotIntegrityError, OSError):
                continue
            except SnapshotDecryptionError as failure:
                first_failure = first_failure or failure
                continue
            return
        if first_failure is not None:
            raise first_failure


def _starts_with_envelope(path: Path) -> bool:
    try:
        with path.open("rb") as handle:
            return is_encrypted(handle.read(len(ENVELOPE_MAGIC)))
    except OSError:
        return False
