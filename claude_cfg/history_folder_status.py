"""Where this computer's history is saved right now, read without changing anything."""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from claude_cfg.config import (
    configured_key_file,
    is_automatic_default,
    is_autosave_enabled,
    is_encryption_enabled,
)
from claude_cfg.history_folder import folder_problem, history_folder_settings, local_history_path
from claude_cfg.providers.read_only_local import ReadOnlyLocalProvider
from claude_cfg.snapshot_index import SnapshotIndexManager

SETUP_DEFAULT = "default"
SETUP_FOLDER = "folder"
SETUP_BACKEND = "backend"


@dataclass(frozen=True)
class FolderStatus:
    setup: str
    storage: str
    history_path: Optional[Path]
    history_folder: Optional[Path]
    computer_id: Optional[str]
    encrypted: bool
    key_file: Optional[Path]
    key_file_present: bool
    versions: Optional[int]
    problem: Optional[str]
    autosave_on: bool
    # Copied from another computer, so saving to the chosen folder is refused.
    copied_from_another_computer: bool = False

    def to_dict(self) -> dict:
        def text(path: Optional[Path]) -> Optional[str]:
            return str(path) if path is not None else None

        return {
            "setup": self.setup,
            "storage": self.storage,
            "history_path": text(self.history_path),
            "history_folder": text(self.history_folder),
            "computer_id": self.computer_id,
            "encrypted": self.encrypted,
            "key_file": text(self.key_file),
            "key_file_present": self.key_file_present,
            "versions": self.versions,
            "available": self.problem is None,
            "problem": self.problem,
            "autosave": self.autosave_on,
            "copied_from_another_computer": self.copied_from_another_computer,
        }


def _setup_kind(cfg: dict) -> str:
    if history_folder_settings(cfg) is not None:
        return SETUP_FOLDER
    return SETUP_DEFAULT if is_automatic_default(cfg) else SETUP_BACKEND


def _version_count(path: Optional[Path], problem: Optional[str]) -> Optional[int]:
    """Versions in a local history; None for a remote backend or a missing folder."""
    if path is None or problem is not None:
        return None
    if not path.is_dir():
        return 0
    return len(SnapshotIndexManager(ReadOnlyLocalProvider(path)).list_parsed_keys())


def read_folder_status(
    cfg: dict, computer_id: Optional[str], copied_from_another_computer: bool = False
) -> FolderStatus:
    """The current setup. ``computer_id`` is this computer's saved id, if any.
    ``copied_from_another_computer`` comes from :mod:`claude_cfg.machine_binding`."""
    settings = history_folder_settings(cfg)
    history_path = local_history_path(cfg)
    problem = folder_problem(cfg)
    key_file = configured_key_file(cfg)
    return FolderStatus(
        setup=_setup_kind(cfg),
        storage=str(cfg.get("storage")),
        history_path=history_path,
        history_folder=settings.folder if settings else None,
        computer_id=settings.computer_id if settings else computer_id,
        encrypted=is_encryption_enabled(cfg),
        key_file=key_file,
        key_file_present=key_file is not None and key_file.is_file(),
        versions=_version_count(history_path, problem),
        problem=problem,
        autosave_on=is_autosave_enabled(cfg),
        copied_from_another_computer=copied_from_another_computer,
    )
