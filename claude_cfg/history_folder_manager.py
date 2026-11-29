"""Changing where this computer's history is saved.

:class:`HistoryFolderManager` starts using a chosen folder, or goes back to
the default local folder. The order of the steps is what keeps a failure
safe: every check runs first (a chosen folder that has gone missing cannot be
copied back from, so going back then needs ``--no-copy``), then the key file is made (it fails before
anything is written to the chosen folder when it cannot be owner-only), then
only this computer's subfolder is created, the versions are copied and
verified, and only then is the config switched. Until that last step the
previous setup is untouched, and the old history is never deleted.
"""

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Optional

from claude_cfg.computer_id import ComputerIdStore
from claude_cfg.config import configured_key_file, is_automatic_default, is_autosave_enabled
from claude_cfg.config import is_encryption_enabled
from claude_cfg.encryption import PassphraseCipher, SnapshotCipher
from claude_cfg.errors import HistoryFolderError, HistoryFolderUnavailableError
from claude_cfg.history_copy import CopyReport, HistoryCopyManager
from claude_cfg.history_folder import HistoryFolderSettings, folder_problem, local_history_path, resolve_chosen_folder
from claude_cfg.history_folder_config import default_history_config, encryption_section, folder_config
from claude_cfg.history_key_setup import FolderEncryptionChoice, HistoryKeySetup, PreparedKey
from claude_cfg.private_file import PRIVATE_DIR_MODE, make_private_dirs
from claude_cfg.providers.local import LocalProvider
from claude_cfg.snapshot_store import SnapshotStore
from claude_cfg.sync_state import SyncStateStore

REPLACE_BACKEND_OPTION = "--replace-backend"
NO_COPY_OPTION = "--no-copy"


@dataclass(frozen=True)
class FolderSwitchResult:
    """What a switch did. ``unchanged`` means it was already set up this way."""

    history_path: Path
    unchanged: bool
    encrypted: bool
    autosave_on: bool
    previous_history_path: Optional[Path] = None
    copy: Optional[CopyReport] = None
    key_file: Optional[Path] = None
    key_created: bool = False
    key_copied_from: Optional[Path] = None
    replaced_backend: Optional[str] = None
    # The history whose versions were left behind because of --no-copy.
    not_copied_from: Optional[Path] = None


@dataclass(frozen=True)
class HistoryFolderDependencies:
    load_config: Callable[[], dict]
    save_config: Callable[[dict], None]
    state_store: SyncStateStore
    id_store: ComputerIdStore
    key_setup: HistoryKeySetup
    default_history_path: Path
    # Reads the current history, given the current config.
    source_store: Callable[[dict], SnapshotStore]
    cipher_factory: Callable[[str], SnapshotCipher] = PassphraseCipher


class HistoryFolderManager:
    def __init__(self, dependencies: HistoryFolderDependencies) -> None:
        self._deps = dependencies

    def use_folder(
        self, raw_folder: str, choice: FolderEncryptionChoice, replace_backend: bool = False
    ) -> FolderSwitchResult:
        """Keep this computer's history in its own subfolder of ``raw_folder``."""
        chosen = resolve_chosen_folder(raw_folder)
        current = self._deps.load_config()
        self._require_switchable(current, replace_backend)
        settings = HistoryFolderSettings(chosen, self._deps.id_store.load_or_create())
        if self._is_current_setup(current, settings.computer_folder, choice):
            return self._unchanged(current)
        prepared = self._deps.key_setup.prepare(choice, chosen)
        if not settings.computer_folder.is_dir():
            settings.computer_folder.mkdir(mode=PRIVATE_DIR_MODE)
        report = self._copy_into(current, settings.computer_folder, prepared, create_missing=False)
        encryption = encryption_section(prepared, self._reading_key(current, choice, report))
        return self._switch(current, folder_config(current, settings, encryption), report, prepared)

    def use_default(
        self, choice: FolderEncryptionChoice, replace_backend: bool = False, copy_versions: bool = True
    ) -> FolderSwitchResult:
        """Go back to the default local history folder in the tool's own folder.

        ``copy_versions`` false (``--no-copy``) switches without copying, the
        way back when the chosen folder has gone missing; its versions stay there.
        """
        current = self._deps.load_config()
        self._require_switchable(current, replace_backend)
        target = self._deps.default_history_path
        if self._is_current_setup(current, target, choice):
            return self._unchanged(current)
        if copy_versions:
            self._require_copyable(current)
        prepared = self._deps.key_setup.prepare(choice, None)
        make_private_dirs(target)
        report = self._copy_into(current, target, prepared, create_missing=True) if copy_versions else None
        encryption = encryption_section(prepared, self._reading_key(current, choice, report))
        result = self._switch(current, default_history_config(current, target, encryption), report, prepared)
        left_behind = local_history_path(current) if is_automatic_default(current) else None
        if copy_versions or left_behind in (None, target):
            return result
        return replace(result, not_copied_from=left_behind)

    @staticmethod
    def _require_copyable(current: dict) -> None:
        """Refuse before anything is written when the chosen folder is missing."""
        problem = folder_problem(current)
        if problem is None:
            return
        raise HistoryFolderUnavailableError(
            f"{problem[0].upper()}{problem[1:]}, so its versions cannot be copied back. If it is "
            "in a synced folder, check that the sync app is running and signed in. To go back "
            f"to the default folder without copying them, add {NO_COPY_OPTION}; they stay where "
            "they are. Nothing was changed."
        )

    @staticmethod
    def _require_switchable(current: dict, replace_backend: bool) -> None:
        if is_automatic_default(current) or replace_backend:
            return
        raise HistoryFolderError(
            f"This computer saves to a backend set up with `claude-cfg init` (storage: "
            f"{current.get('storage')}). Add {REPLACE_BACKEND_OPTION} to replace it; the versions "
            "on that backend are not copied and stay where they are. Nothing was changed."
        )

    def _is_current_setup(self, current: dict, target: Path, choice: FolderEncryptionChoice) -> bool:
        if not is_automatic_default(current) or local_history_path(current) != target:
            return False
        if not choice.encrypts:
            return not is_encryption_enabled(current)
        keys = self._deps.key_setup
        return (
            is_encryption_enabled(current)
            and configured_key_file(current) == keys.tool_key_path
            and keys.already_satisfies(choice)
        )

    def _unchanged(self, current: dict) -> FolderSwitchResult:
        return FolderSwitchResult(
            history_path=local_history_path(current),
            unchanged=True,
            encrypted=is_encryption_enabled(current),
            autosave_on=is_autosave_enabled(current),
            key_file=configured_key_file(current),
        )

    def _copy_into(
        self, current: dict, target: Path, prepared: PreparedKey, create_missing: bool
    ) -> Optional[CopyReport]:
        """Copy the automatic history's versions into ``target``. A backend set
        up with ``init`` is shared by several computers, so nothing is copied from it."""
        if not is_automatic_default(current):
            return None
        provider = LocalProvider({"local": {"path": str(target), "create_missing": create_missing}})
        cipher = self._deps.cipher_factory(prepared.key_text) if prepared.key_text else None
        return HistoryCopyManager(self._deps.source_store(current), provider, cipher).copy_all()

    @staticmethod
    def _reading_key(
        current: dict, choice: FolderEncryptionChoice, report: Optional[CopyReport]
    ) -> Optional[Path]:
        """Without encryption, keep naming the old key file while encrypted
        versions stay in the target, so they can still be read."""
        if choice.encrypts or report is None or not report.left_encrypted:
            return None
        return configured_key_file(current)

    def _switch(
        self, current: dict, updated: dict, report: Optional[CopyReport], prepared: PreparedKey
    ) -> FolderSwitchResult:
        self._deps.save_config(updated)
        self._carry_state(report)
        return FolderSwitchResult(
            history_path=local_history_path(updated),
            unchanged=False,
            encrypted=prepared.key_text is not None,
            autosave_on=is_autosave_enabled(updated),
            previous_history_path=local_history_path(current),
            copy=report,
            key_file=prepared.key_file,
            key_created=prepared.created,
            key_copied_from=prepared.copied_from,
            replaced_backend=None if is_automatic_default(current) else str(current.get("storage")),
        )

    def _carry_state(self, report: Optional[CopyReport]) -> None:
        """Point the saved state at the copy of the version it names, so it
        stays valid. After replacing a shared backend the state is dropped,
        so the first automatic save starts this computer's own history."""
        store = self._deps.state_store
        if report is None:
            store.restore(None)
            return
        state = store.load()
        if state is not None and state.snapshot_key in report.key_map:
            store.save(replace(state, snapshot_key=report.key_map[state.snapshot_key]))
