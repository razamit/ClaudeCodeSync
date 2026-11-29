"""Changing where this computer's history is saved.

:class:`HistoryFolderManager` starts using a chosen folder, or goes back to
the default local folder. The order of the steps is what keeps a failure
safe: the whole switch holds the auto-save lock; every check runs first (a
chosen folder that has gone missing cannot be copied back from, so going
back then needs ``--no-copy``), then the key file is made (it fails before
anything is written to the chosen folder when it cannot be owner-only), then
only this computer's subfolder is created, the versions are copied and
verified, and only then is the config switched. Until that last step the
previous setup is untouched, the old history is never deleted, and a key
file or id file this switch made is removed again if it fails
(:mod:`claude_cfg.folder_switch_guard`).
"""

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Optional

from claude_cfg.computer_id import ComputerIdStore
from claude_cfg.config import configured_key_file, is_automatic_default, is_autosave_enabled
from claude_cfg.config import is_encryption_enabled
from claude_cfg.config_backup import ConfigFileBackup
from claude_cfg.encryption import PassphraseCipher, SnapshotCipher
from claude_cfg.errors import HistoryFolderError, HistoryFolderUnavailableError
from claude_cfg.exclusive_lock import ExclusiveFileLock
from claude_cfg.folder_switch_guard import CreatedPaths, SwitchLock
from claude_cfg.history_copy import CopyReport, HistoryCopyManager
from claude_cfg.history_folder import HistoryFolderSettings, expand_home, folder_problem, local_history_path
from claude_cfg.history_folder import resolve_chosen_folder
from claude_cfg.history_folder_config import default_history_config, encryption_section, folder_config
from claude_cfg.history_key_setup import FolderEncryptionChoice, FolderEncryptionMode, HistoryKeySetup
from claude_cfg.history_key_setup import PreparedKey
from claude_cfg.private_file import PRIVATE_DIR_MODE, make_private_dirs
from claude_cfg.providers.local import LocalProvider
from claude_cfg.reading_keys import reading_keys
from claude_cfg.snapshot_store import SnapshotStore
from claude_cfg.sync_state import SyncStateStore

REPLACE_BACKEND_OPTION = "--replace-backend"
NO_COPY_OPTION = "--no-copy"


def cannot_write_message(folder: Path) -> str:
    return f"This computer cannot write to {folder}. Nothing was switched."


def require_copyable(current: dict) -> None:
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


def require_switchable(current: dict, replace_backend: bool) -> None:
    if is_automatic_default(current) or replace_backend:
        return
    raise HistoryFolderError(
        f"This computer saves to a backend set up with `claude-cfg init` (storage: "
        f"{current.get('storage')}). Add {REPLACE_BACKEND_OPTION} to replace it; the versions "
        "on that backend are not copied and stay where they are. Nothing was changed."
    )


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
    # The copy of the old config kept when a backend was replaced.
    config_backup: Optional[Path] = None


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
    # Held for the whole switch; None switches without a lock.
    switch_lock: Optional[ExclusiveFileLock] = None
    # Copies the config before a backend set up with ``init`` is replaced.
    config_backup: Optional[ConfigFileBackup] = None


@dataclass(frozen=True)
class _SwitchPlan:
    """One switch in progress: the config before it and the history it moves to."""

    current: dict
    target: Path
    choice: FolderEncryptionChoice
    created: CreatedPaths


class HistoryFolderManager:
    def __init__(self, dependencies: HistoryFolderDependencies) -> None:
        self._deps = dependencies
        self._lock = SwitchLock(dependencies.switch_lock)

    def use_folder(
        self, raw_folder: str, choice: FolderEncryptionChoice, replace_backend: bool = False
    ) -> FolderSwitchResult:
        """Keep this computer's history in its own subfolder of ``raw_folder``."""
        chosen = resolve_chosen_folder(raw_folder)
        with self._lock.held():
            current = self._deps.load_config()
            require_switchable(current, replace_backend)
            created = CreatedPaths()
            try:
                return self._use_folder_locked(raw_folder, chosen, current, choice, created)
            except BaseException:
                created.remove_new()
                raise

    def _use_folder_locked(
        self, raw_folder: str, chosen: Path, current: dict, choice: FolderEncryptionChoice, created: CreatedPaths
    ) -> FolderSwitchResult:
        id_is_new = created.watch(self._deps.id_store.path)
        settings = HistoryFolderSettings(chosen, self._deps.id_store.load_or_create())
        if self._is_current_setup(current, settings.computer_folder, choice):
            return self._unchanged(current)
        plan = _SwitchPlan(current, settings.computer_folder, choice, created)
        prepared = self._prepare_key(plan, chosen)
        if id_is_new:
            created.watch(settings.computer_folder)
        try:
            if not settings.computer_folder.is_dir():
                settings.computer_folder.mkdir(mode=PRIVATE_DIR_MODE)
            report = self._copy_into(plan, prepared, create_missing=False)
        except OSError:
            raise HistoryFolderError(cannot_write_message(expand_home(raw_folder))) from None
        encryption = encryption_section(prepared, self._reading_settings(plan, report))
        return self._switch(plan, folder_config(current, settings, encryption), report, prepared)

    def use_default(
        self,
        choice: Optional[FolderEncryptionChoice],
        replace_backend: bool = False,
        copy_versions: bool = True,
    ) -> FolderSwitchResult:
        """Go back to the default local history folder in the tool's own folder.

        ``choice`` None (no encryption option given) keeps a computer that
        already saves there exactly as it is, and otherwise means no
        encryption. ``copy_versions`` false (``--no-copy``) switches without
        copying, the way back when the chosen folder has gone missing; its
        versions stay there.
        """
        with self._lock.held():
            current = self._deps.load_config()
            require_switchable(current, replace_backend)
            created = CreatedPaths()
            try:
                return self._use_default_locked(current, choice, copy_versions, created)
            except BaseException:
                created.remove_new()
                raise

    def _use_default_locked(
        self, current: dict, choice: Optional[FolderEncryptionChoice], copy_versions: bool, created: CreatedPaths
    ) -> FolderSwitchResult:
        target = self._deps.default_history_path
        if choice is None and self._saves_to(current, target):
            return self._unchanged(current)
        choice = choice or FolderEncryptionChoice(FolderEncryptionMode.PLAIN)
        if self._is_current_setup(current, target, choice):
            return self._unchanged(current)
        if copy_versions:
            require_copyable(current)
        plan = _SwitchPlan(current, target, choice, created)
        prepared = self._prepare_key(plan, None)
        try:
            make_private_dirs(target)
            report = self._copy_into(plan, prepared, create_missing=True) if copy_versions else None
        except OSError:
            raise HistoryFolderError(cannot_write_message(target)) from None
        encryption = encryption_section(prepared, self._reading_settings(plan, report))
        result = self._switch(plan, default_history_config(current, target, encryption), report, prepared)
        left_behind = local_history_path(current) if is_automatic_default(current) else None
        if copy_versions or left_behind in (None, target):
            return result
        return replace(result, not_copied_from=left_behind)

    @staticmethod
    def _saves_to(current: dict, target: Path) -> bool:
        return is_automatic_default(current) and local_history_path(current) == target

    def _is_current_setup(self, current: dict, target: Path, choice: FolderEncryptionChoice) -> bool:
        if not self._saves_to(current, target):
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

    def _prepare_key(self, plan: _SwitchPlan, chosen_folder: Optional[Path]) -> PreparedKey:
        """The key for the switch; a key file it makes is removed if the switch fails."""
        plan.created.watch(self._deps.key_setup.tool_key_path)
        return self._deps.key_setup.prepare(plan.choice, chosen_folder)

    def _readers(self, plan: _SwitchPlan) -> list:
        """The keys that open versions left encrypted in a target without encryption."""
        if plan.choice.encrypts:
            return []
        return reading_keys(plan.current, self._deps.key_setup.tool_key_path, self._deps.cipher_factory)

    def _copy_into(self, plan: _SwitchPlan, prepared: PreparedKey, create_missing: bool) -> Optional[CopyReport]:
        """Copy the automatic history's versions into the target. A backend set
        up with ``init`` is shared by several computers, so nothing is copied from it."""
        if not is_automatic_default(plan.current):
            return None
        provider = LocalProvider({"local": {"path": str(plan.target), "create_missing": create_missing}})
        cipher = self._deps.cipher_factory(prepared.key_text) if prepared.key_text else None
        readers = [reader.cipher for reader in self._readers(plan)]
        return HistoryCopyManager(self._deps.source_store(plan.current), provider, cipher, readers).copy_all()

    def _reading_settings(self, plan: _SwitchPlan, report: Optional[CopyReport]) -> Optional[dict]:
        """Without encryption, keep what opens the versions left encrypted in
        the target (the key that the copy found opens them)."""
        if plan.choice.encrypts or report is None or report.reader_index is None:
            return None
        return dict(self._readers(plan)[report.reader_index].settings)

    def _switch(
        self, plan: _SwitchPlan, updated: dict, report: Optional[CopyReport], prepared: PreparedKey
    ) -> FolderSwitchResult:
        current = plan.current
        backup = self._backup_replaced_backend(current)
        self._deps.save_config(updated)
        plan.created.forget()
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
            config_backup=backup,
        )

    def _backup_replaced_backend(self, current: dict) -> Optional[Path]:
        if is_automatic_default(current) or self._deps.config_backup is None:
            return None
        return self._deps.config_backup.save_copy()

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
