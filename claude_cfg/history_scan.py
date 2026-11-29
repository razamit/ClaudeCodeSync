"""Finding the histories in a chosen folder, without changing anything.

Each subfolder that holds ``snapshots/`` or ``index.json`` is one computer's
history. A history directly at the top of the folder (what ``claude-cfg
init`` with the local backend makes) is listed as its own entry, of kind
``root``. Reading goes through :class:`ReadOnlyLocalProvider`, so a scan
never writes, never creates a folder and never asks for a key: whether a
version is encrypted is read from its name.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from claude_cfg.providers.read_only_local import ReadOnlyLocalProvider
from claude_cfg.session_start_notice import safe_machine_name
from claude_cfg.snapshot_index import INDEX_KEY, UNKNOWN_MACHINE, SnapshotEntry, SnapshotIndexManager
from claude_cfg.snapshot_keys import SNAPSHOT_PREFIX

KIND_COMPUTER = "computer"
KIND_ROOT = "root"
_SNAPSHOTS_FOLDER = SNAPSHOT_PREFIX.rstrip("/")


def holds_history(folder: Path) -> bool:
    """Whether ``folder`` looks like a history: ``snapshots/`` or ``index.json``."""
    return (folder / _SNAPSHOTS_FOLDER).is_dir() or (folder / INDEX_KEY).is_file()


@dataclass(frozen=True)
class FoundHistory:
    """One history found by a scan."""

    kind: str
    path: Path
    computer_id: Optional[str]
    computer_name: str
    versions: int
    newest_version: Optional[int]
    newest_timestamp: Optional[str]
    encrypted_versions: int
    empty_files: int
    this_computer: bool

    @property
    def encrypted(self) -> bool:
        """Every version is encrypted, so reading any of them needs the key file."""
        return self.versions > 0 and self.encrypted_versions == self.versions

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "computer_id": self.computer_id,
            "computer_name": self.computer_name,
            "path": str(self.path),
            "versions": self.versions,
            "newest_version": self.newest_version,
            "newest_timestamp": self.newest_timestamp,
            "encrypted": self.encrypted,
            "encrypted_versions": self.encrypted_versions,
            "empty_version_files": self.empty_files,
            "this_computer": self.this_computer,
        }


def _computer_name(entries: List[SnapshotEntry]) -> str:
    """The machine name of the newest version that has one, cleaned for display."""
    for entry in reversed(entries):
        if entry.machine and entry.machine != UNKNOWN_MACHINE:
            return safe_machine_name(entry.machine)
    return UNKNOWN_MACHINE


class HistoryScanManager:
    """Scans one folder. ``this_computer_id`` marks this computer's own entry."""

    def __init__(self, this_computer_id: Optional[str]) -> None:
        self._this_computer_id = this_computer_id

    def scan(self, folder: Path) -> List[FoundHistory]:
        """Computer histories sorted by name, then the root history if any."""
        found = [
            self._describe(child, KIND_COMPUTER, child.name)
            for child in sorted(folder.iterdir(), key=lambda path: path.name.casefold())
            if child.is_dir() and holds_history(child)
        ]
        if holds_history(folder):
            found.append(self._describe(folder, KIND_ROOT, None))
        return found

    def _describe(self, folder: Path, kind: str, computer_id: Optional[str]) -> FoundHistory:
        entries = SnapshotIndexManager(ReadOnlyLocalProvider(folder)).load_entries()
        newest = entries[-1] if entries else None
        return FoundHistory(
            kind=kind,
            path=folder,
            computer_id=computer_id,
            computer_name=_computer_name(entries),
            versions=len(entries),
            newest_version=newest.snapshot_id if newest else None,
            newest_timestamp=newest.timestamp if newest else None,
            encrypted_versions=sum(1 for entry in entries if entry.encrypted),
            empty_files=sum(1 for entry in entries if _is_empty(folder / entry.key)),
            this_computer=computer_id is not None and computer_id == self._this_computer_id,
        )


def _is_empty(path: Path) -> bool:
    try:
        return path.stat().st_size == 0
    except OSError:
        return True
