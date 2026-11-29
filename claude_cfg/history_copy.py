"""Copying this computer's versions into the history it moves to.

When a computer starts using a chosen folder (or goes back to the default
local folder), its versions are copied, not moved, so the history continues
and the old one stays where it was. Each copy keeps its id, time stamp,
message slug and random suffix; only the extension follows the target's
encryption, so a version copied into an encrypted folder is encrypted and a
plain version never lands in a synced folder that is meant to be encrypted.

Copies are write-once: a version whose name is already in the target is
checked, never rewritten. Every new copy is read back and compared with the
original before the next one is made. A target that already holds a
different version under the same number stops the copy before anything is
written.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from claude_cfg.encryption import SnapshotCipher, is_encrypted
from claude_cfg.errors import ClaudeCfgError, HistoryCopyError
from claude_cfg.providers.base import StorageProvider
from claude_cfg.snapshot_index import SnapshotEntry, SnapshotIndexManager
from claude_cfg.snapshot_keys import ENCRYPTED_EXTENSION, PLAIN_EXTENSION, ParsedSnapshotKey
from claude_cfg.snapshot_store import SnapshotStore


def base_key(key: str) -> str:
    """A snapshot key without its ``.zip`` or ``.zip.enc`` extension."""
    for extension in (ENCRYPTED_EXTENSION, PLAIN_EXTENSION):
        if key.endswith(extension):
            return key[: -len(extension)]
    return key


@dataclass
class CopyReport:
    """What a copy did. ``key_map`` maps each source key to its target key."""

    copied: int = 0
    already_there: int = 0
    left_plain: int = 0
    left_encrypted: int = 0
    key_map: Dict[str, str] = field(default_factory=dict)


class HistoryCopyManager:
    """Copies every version of ``source`` into ``target``.

    ``target_cipher`` encrypts the copies; None stores them plain.
    """

    def __init__(
        self,
        source: SnapshotStore,
        target: StorageProvider,
        target_cipher: Optional[SnapshotCipher],
    ) -> None:
        self._source = source
        self._target = target
        self._cipher = target_cipher
        self._target_index = SnapshotIndexManager(target)

    def copy_all(self) -> CopyReport:
        entries = self._source.list_entries()
        existing = {base_key(p.key): p for p in self._target_index.list_parsed_keys()}
        self._refuse_clashes(entries, existing)
        report = CopyReport()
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
                    "Nothing was copied and nothing was switched."
                )

    def _count_existing(self, entry: SnapshotEntry, present: ParsedSnapshotKey, report: CopyReport) -> None:
        report.key_map[entry.key] = present.key
        blob = self._target.download(present.key)
        if not is_encrypted(blob):
            if self._cipher is not None:
                report.left_plain += 1
        elif self._cipher is None:
            report.left_encrypted += 1
        else:
            self._open_or_refuse(entry.snapshot_id, blob)
        report.already_there += 1

    def _open_or_refuse(self, snapshot_id: int, blob: bytes) -> None:
        try:
            self._cipher.decrypt(blob)
        except ClaudeCfgError:
            raise HistoryCopyError(
                f"Version {snapshot_id} is already in the target but does not open with this "
                "key. Nothing was switched."
            ) from None

    def _read_source(self, entry: SnapshotEntry) -> bytes:
        try:
            return self._source.fetch(entry).zip_bytes
        except ClaudeCfgError as error:
            raise HistoryCopyError(
                f"Version {entry.snapshot_id} could not be read from the current history: "
                f"{error} Nothing was switched."
            ) from None

    def _copy_one(self, entry: SnapshotEntry) -> SnapshotEntry:
        zip_bytes = self._read_source(entry)
        encrypted = self._cipher is not None
        key = base_key(entry.key) + (ENCRYPTED_EXTENSION if encrypted else PLAIN_EXTENSION)
        if self._target.exists(key):
            raise HistoryCopyError(f"{key} already exists in the target. Nothing was switched.")
        payload = self._cipher.encrypt(zip_bytes) if encrypted else zip_bytes
        self._target.upload(key, payload)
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
            self._target_index.save_cache(self._target_index.load_entries(known_entries=copied))
        except Exception:  # noqa: BLE001 - the cache is only a cache
            pass
