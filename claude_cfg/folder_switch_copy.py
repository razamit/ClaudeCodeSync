"""The copy step of a folder switch, and what keeps the target readable.

:class:`FolderSwitchCopy` copies the automatic history's versions into the
target (a backend set up with ``init`` is shared by several computers, so
nothing is copied from it), reporting each file it writes to the switch's
:class:`~claude_cfg.folder_switch_guard.CreatedPaths`. Then it opens the
newest encrypted version that only the target holds
(:mod:`claude_cfg.target_version_check`), also when the copy was skipped:

- with a key for the target, a version that key does not open stops the
  switch before the config is written;
- without encryption, the reading key that opened the versions left
  encrypted in the target is kept in the config (:mod:`claude_cfg.reading_keys`),
  except ``CLAUDE_CFG_PASSPHRASE``, which is never saved: the outcome then
  says that those versions open only while it is set.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

from claude_cfg.config import is_automatic_default
from claude_cfg.encryption import SnapshotCipher
from claude_cfg.errors import ClaudeCfgError, HistoryCopyError
from claude_cfg.folder_switch_guard import CreatedPaths
from claude_cfg.history_copy import CopyReport, HistoryCopyManager
from claude_cfg.history_key_setup import FolderEncryptionChoice, PreparedKey
from claude_cfg.providers.local import LocalProvider
from claude_cfg.providers.read_only_local import ReadOnlyLocalProvider
from claude_cfg.reading_keys import ReadingKey, ReadingKeySources, reading_keys
from claude_cfg.snapshot_store import SnapshotStore
from claude_cfg.target_version_check import TargetVersionCheck, unreadable_after_switch_message


@dataclass(frozen=True)
class CopyRequest:
    """One switch's copy: from ``current``'s history into ``target``."""

    current: dict = field(repr=False)
    target: Path
    choice: FolderEncryptionChoice
    prepared: PreparedKey
    created: CreatedPaths = field(repr=False)
    # The target folder may be made by the copy (the default folder).
    create_missing: bool = False
    copy_versions: bool = True


@dataclass(frozen=True)
class CopyOutcome:
    """The copy's report (None when nothing was copied) and the settings
    that keep the versions left encrypted in the target readable."""

    report: Optional[CopyReport]
    reading_settings: Optional[dict] = field(default=None, repr=False)
    needs_passphrase_variable: bool = False


class FolderSwitchCopy:
    def __init__(
        self,
        source_store: Callable[[dict], SnapshotStore],
        cipher_factory: Callable[[str], SnapshotCipher],
        reading_sources: ReadingKeySources,
    ) -> None:
        self._source_store = source_store
        self._cipher_factory = cipher_factory
        self._reading_sources = reading_sources

    def run(self, request: CopyRequest) -> CopyOutcome:
        readers = [] if request.choice.encrypts else reading_keys(request.current, self._reading_sources)
        report = self._copy(request, readers) if request.copy_versions else None
        reader_index = report.reader_index if report is not None else None
        if request.choice.encrypts or reader_index is None:
            reader_index = self._check_target_only(request, report, readers)
        if request.choice.encrypts or reader_index is None:
            return CopyOutcome(report)
        reader = readers[reader_index]
        return CopyOutcome(report, dict(reader.settings), needs_passphrase_variable=reader.from_environment)

    def _copy(self, request: CopyRequest, readers: List[ReadingKey]) -> Optional[CopyReport]:
        if not is_automatic_default(request.current):
            return None
        provider = LocalProvider({"local": {"path": str(request.target), "create_missing": request.create_missing}})
        key_text = request.prepared.key_text
        return HistoryCopyManager(
            self._source_store(request.current),
            provider,
            self._cipher_factory(key_text) if key_text else None,
            [reader.cipher for reader in readers],
            written=lambda key: request.created.written(request.target / key),
        ).copy_all()

    def _check_target_only(
        self, request: CopyRequest, report: Optional[CopyReport], readers: List[ReadingKey]
    ) -> Optional[int]:
        """Open the newest encrypted version only the target holds. Returns
        the index of the reader that opens it, for a target without encryption."""
        if not request.target.is_dir():
            return None
        checked = set(report.key_map.values()) if report is not None else set()
        version = TargetVersionCheck(ReadOnlyLocalProvider(request.target)).newest_unchecked(checked)
        if version is None:
            return None
        key_text = request.prepared.key_text
        if key_text is not None:
            if not _opens(self._cipher_factory(key_text), version.envelope):
                raise HistoryCopyError(unreadable_after_switch_message(version.snapshot_id))
            return None
        return next((index for index, reader in enumerate(readers) if _opens(reader.cipher, version.envelope)), None)


def _opens(cipher: SnapshotCipher, envelope: bytes) -> bool:
    try:
        cipher.decrypt(envelope)
    except ClaudeCfgError:
        return False
    return True
