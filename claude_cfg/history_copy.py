"""Copying this computer's versions into the history it moves to.

When a computer starts using a chosen folder (or goes back to the default
local folder), its versions are copied, not moved, so the history continues
and the old one stays where it was. Each copy keeps its id, time stamp,
message slug and random suffix; only the extension follows the target's
encryption, so a version copied into an encrypted folder is encrypted and a
plain version never lands in a synced folder that is meant to be encrypted.

Copies are write-once: a version whose name is already in the target is
checked, never rewritten. The check opens it (with the target's key, or for
a target without encryption with the first key this computer has that opens
it) and compares it with this computer's version, so an empty, cut-short or
swapped file stops the switch. Every new copy is read back and compared with
the original before the next one is made. A target that already holds a
different version under the same number stops the copy before anything is
written.
"""

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence

from claude_cfg.damaged_snapshot import is_truncated_envelope, require_readable_zip
from claude_cfg.encryption import SnapshotCipher, is_encrypted
from claude_cfg.errors import ClaudeCfgError, HistoryCopyError
from claude_cfg.providers.base import StorageProvider
from claude_cfg.passphrase import PASSPHRASE_ENV_VAR
from claude_cfg.snapshot_index import INDEX_KEY, SnapshotEntry, SnapshotIndexManager
from claude_cfg.snapshot_keys import ENCRYPTED_EXTENSION, PLAIN_EXTENSION, ParsedSnapshotKey
from claude_cfg.snapshot_store import SnapshotStore


def base_key(key: str) -> str:
    """A snapshot key without its ``.zip`` or ``.zip.enc`` extension."""
    for extension in (ENCRYPTED_EXTENSION, PLAIN_EXTENSION):
        if key.endswith(extension):
            return key[: -len(extension)]
    return key


TARGET_REFUSAL_END = "Nothing was switched."
REUSE_FOLDER_ADVICE = (
    " To save to a synced folder again, choose a different folder. The versions in this one "
    "stay readable with --from."
)


def _ignore_written(key: str) -> None:
    """The default for a copy whose caller does not track what it wrote."""


@dataclass
class CopyReport:
    """What a copy did. ``key_map`` maps each source key to its target key.

    ``reader_index`` is the position in ``existing_readers`` of the key that
    opened the encrypted versions left in a target without encryption.
    ``target_held`` is how many versions the target held before the copy,
    the ones ``already_there`` counts and any others.
    """

    copied: int = 0
    already_there: int = 0
    target_held: int = 0
    left_plain: int = 0
    left_encrypted: int = 0
    key_map: Dict[str, str] = field(default_factory=dict)
    reader_index: Optional[int] = None


class HistoryCopyManager:
    """Copies every version of ``source`` into ``target``.

    ``target_cipher`` encrypts the copies; None stores them plain.
    ``existing_readers`` are the keys this computer has, tried in order on
    an encrypted version already in a target that has no ``target_cipher``.
    ``written`` is told the key of each file the copy writes into the target
    that was not there before (each version file and a new ``index.json``),
    as soon as it is written, so a switch that fails can remove exactly those.
    """

    def __init__(
        self,
        source: SnapshotStore,
        target: StorageProvider,
        target_cipher: Optional[SnapshotCipher],
        existing_readers: Sequence[SnapshotCipher] = (),
        written: Callable[[str], None] = _ignore_written,
    ) -> None:
        self._source = source
        self._target = target
        self._cipher = target_cipher
        self._readers = list(existing_readers)
        self._target_index = SnapshotIndexManager(target)
        self._written = written

    def copy_all(self) -> CopyReport:
        entries = self._source.list_entries()
        existing = {base_key(p.key): p for p in self._target_index.list_parsed_keys()}
        self._refuse_clashes(entries, existing)
        report = CopyReport(target_held=len(existing))
        copied_entries: List[SnapshotEntry] = []
        for entry in entries:
            present = existing.get(base_key(entry.key))
            if present is not None:
                self._count_existing(entry, present, report)
                continue
            copied_entries.append(self._copy_one(entry))
            report.key_map[entry.key] = copied_entries[-1].key
            report.copied += 1
        if copied_entries:
            self._update_index(copied_entries)
        return report

    @staticmethod
    def _refuse_clashes(entries: List[SnapshotEntry], existing: Dict[str, ParsedSnapshotKey]) -> None:
        taken_ids = {parsed.snapshot_id: name for name, parsed in existing.items()}
        for entry in entries:
            name = base_key(entry.key)
            if name not in existing and entry.snapshot_id in taken_ids:
                raise HistoryCopyError(
                    f"The target already holds a different version {entry.snapshot_id} "
                    f"({taken_ids[entry.snapshot_id]}), so this history cannot continue there. "
                    "Nothing was copied and nothing was switched." + REUSE_FOLDER_ADVICE
                )

    def _count_existing(self, entry: SnapshotEntry, present: ParsedSnapshotKey, report: CopyReport) -> None:
        """Check a version already in the target against this computer's copy."""
        report.key_map[entry.key] = present.key
        blob = self._target.download(present.key)
        if is_truncated_envelope(blob):
            raise HistoryCopyError(_not_the_same_message(entry.snapshot_id))
        if not is_encrypted(blob):
            if self._cipher is not None:
                report.left_plain += 1
            readable = blob
        elif self._cipher is None:
            report.left_encrypted += 1
            readable = self._open_left_encrypted(entry.snapshot_id, blob, report)
        else:
            readable = self._open_or_refuse(entry.snapshot_id, blob)
        if readable != self._read_source(entry):
            raise HistoryCopyError(_not_the_same_message(entry.snapshot_id))
        report.already_there += 1

    def _open_or_refuse(self, snapshot_id: int, blob: bytes) -> bytes:
        try:
            return self._cipher.decrypt(blob)
        except ClaudeCfgError:
            raise HistoryCopyError(
                f"Version {snapshot_id} is already in the target but does not open with this "
                "key. Nothing was switched."
            ) from None

    def _open_left_encrypted(self, snapshot_id: int, blob: bytes, report: CopyReport) -> bytes:
        """Open an encrypted version left in a target without encryption,
        with the key that opened the others first, then the rest in order."""
        order = list(range(len(self._readers)))
        if report.reader_index is not None:
            order.remove(report.reader_index)
            order.insert(0, report.reader_index)
        for index in order:
            try:
                readable = self._readers[index].decrypt(blob)
            except ClaudeCfgError:
                continue
            if report.reader_index is None:
                report.reader_index = index
            return readable
        raise HistoryCopyError(no_key_opens_message(snapshot_id))

    def _read_source(self, entry: SnapshotEntry) -> bytes:
        """This computer's version as a plain zip, checked to be whole."""
        try:
            zip_bytes = self._source.fetch(entry).zip_bytes
            require_readable_zip(entry.snapshot_id, zip_bytes)
            return zip_bytes
        except (ClaudeCfgError, OSError) as error:
            raise HistoryCopyError(
                f"Version {entry.snapshot_id} could not be read from the current history: "
                f"{_reason(error)} Nothing was switched."
            ) from None

    def _copy_one(self, entry: SnapshotEntry) -> SnapshotEntry:
        zip_bytes = self._read_source(entry)
        encrypted = self._cipher is not None
        key = base_key(entry.key) + (ENCRYPTED_EXTENSION if encrypted else PLAIN_EXTENSION)
        if self._target.exists(key):
            raise HistoryCopyError(f"{key} already exists in the target. Nothing was switched.")
        payload = self._cipher.encrypt(zip_bytes) if encrypted else zip_bytes
        self._target.upload(key, payload)
        self._written(key)
        self._verify(entry.snapshot_id, key, zip_bytes)
        return SnapshotEntry(
            snapshot_id=entry.snapshot_id, timestamp=entry.timestamp, key=key,
            message=entry.message, machine=entry.machine, encrypted=encrypted,
            metadata_known=entry.metadata_known, automatic=entry.automatic,
        )

    def _verify(self, snapshot_id: int, key: str, zip_bytes: bytes) -> None:
        """Read the copy back; remove it and stop when it is not the same."""
        stored = self._target.download(key)
        try:
            readable = self._cipher.decrypt(stored) if self._cipher is not None else stored
        except ClaudeCfgError:
            readable = b""
        if readable != zip_bytes:
            self._target.delete(key)
            raise HistoryCopyError(
                f"The copy of version {snapshot_id} did not read back the same, so it was "
                "removed. Nothing was switched."
            )

    def _update_index(self, copied: List[SnapshotEntry]) -> None:
        """Record the copies' messages in the target's cache. Never fails the copy."""
        try:
            index_is_new = not self._target.exists(INDEX_KEY)
            self._target_index.save_cache(self._target_index.load_entries(known_entries=copied))
            if index_is_new:
                self._written(INDEX_KEY)
        except Exception:  # noqa: BLE001 - the cache is only a cache
            pass


def no_key_opens_message(snapshot_id: int) -> str:
    """An encrypted version in the target that nothing on this computer opens."""
    return (
        f"Version {snapshot_id} is already in the target, encrypted, and no key on this computer "
        "opens it. It needs the key file or the passphrase it was saved with: give a copy of the "
        f"key file with --key-file, or set {PASSPHRASE_ENV_VAR} to the passphrase and run this "
        "again. Nothing was switched."
    )


def _not_the_same_message(snapshot_id: int) -> str:
    return (
        f"Version {snapshot_id} is already in the target, but that file is damaged or not the "
        f"same as this computer's version {snapshot_id}. Nothing was switched."
    )


def _reason(error: BaseException) -> str:
    """An error's own message, or for a file system error only its kind."""
    if isinstance(error, ClaudeCfgError):
        text = str(error).rstrip()
        return text if text.endswith(".") else f"{text}."
    return f"{type(error).__name__}."
