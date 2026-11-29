"""Changing where this computer's history is saved.

:class:`HistoryFolderManager` starts using a chosen folder, or goes back to
the default local folder. The order of the steps is what keeps a failure
safe: the whole switch holds the auto-save lock; every check runs first (a
chosen folder that has gone missing cannot be copied back from, so going
back then needs ``--no-copy``), then the key file is made (it fails before
anything is written to the chosen folder when it cannot be owner-only), then
only this computer's subfolder is created, the versions are copied and
verified, and only then is the config switched. Until that last step the
previous setup is untouched, the old history is never deleted, and what
this switch made (a key file, an id file, the version files it copied, a new
subfolder once it is empty again) is removed again if it fails
(:mod:`claude_cfg.folder_switch_guard`), except the id file and key file
that what could not be removed still needs (:mod:`claude_cfg.switch_leftovers`).
A switch that writes a config
without a passphrase or key file the old one held keeps a copy of the old
config first (:mod:`claude_cfg.config_backup`).
"""

import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable, Mapping, Optional, Tuple

from claude_cfg.computer_id import ComputerIdStore
from claude_cfg.config import configured_key_file, is_automatic_default, is_autosave_enabled
from claude_cfg.config import is_encryption_enabled
from claude_cfg.config_backup import ConfigFileBackup
from claude_cfg.encryption import PassphraseCipher, SnapshotCipher
from claude_cfg.errors import HistoryFolderError, HistoryFolderUnavailableError
from claude_cfg.exclusive_lock import ExclusiveFileLock
from claude_cfg.folder_switch_copy import CopyOutcome, CopyRequest, FolderSwitchCopy
from claude_cfg.folder_switch_guard import SwitchCleanup, SwitchLock
from claude_cfg.history_copy import CopyReport
from claude_cfg.history_folder import HistoryFolderSettings, expand_home, folder_problem, local_history_path
from claude_cfg.history_folder import resolve_chosen_folder
from claude_cfg.history_folder_config import default_history_config, drops_a_key, encryption_section
from claude_cfg.history_folder_config import folder_config
from claude_cfg.history_key_setup import FolderEncryptionChoice, FolderEncryptionMode, HistoryKeySetup
from claude_cfg.history_key_setup import PreparedKey
from claude_cfg.private_file import PRIVATE_DIR_MODE, make_private_dirs
from claude_cfg.reading_keys import ReadingKeySources
from claude_cfg.snapshot_keys import SNAPSHOT_PREFIX
from claude_cfg.snapshot_store import SnapshotStore
from claude_cfg.switch_leftovers import SwitchLeftovers, cleaned_up_on_failure
from claude_cfg.sync_state import SyncStateStore

REPLACE_BACKEND_OPTION = "--replace-backend"
NO_COPY_OPTION = "--no-copy"
_SNAPSHOTS_FOLDER = SNAPSHOT_PREFIX.rstrip("/")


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
    # The copy of the old config kept when the switch dropped settings from it.
    config_backup: Optional[Path] = None
    # The versions left encrypted in the target open only with CLAUDE_CFG_PASSPHRASE.
    needs_passphrase_variable: bool = False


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
    # Copies the config before a switch drops settings from it.
    config_backup: Optional[ConfigFileBackup] = None
    # Where CLAUDE_CFG_PASSPHRASE is read from, as a reading key.
    environment: Mapping[str, str] = field(default_factory=lambda: os.environ, repr=False)


@dataclass(frozen=True)
class _SwitchPlan:
    """One switch in progress: the config before it and the history it moves to.
    The config can hold a saved passphrase, so it is never part of a repr."""

    current: dict = field(repr=False)
    target: Path
    choice: FolderEncryptionChoice
    cleanup: SwitchCleanup = field(repr=False)
    leftovers: SwitchLeftovers = field(repr=False)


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
            cleanup = SwitchCleanup(self._deps.load_config)
            leftovers = SwitchLeftovers(cleanup.created, chosen)
            with cleaned_up_on_failure(cleanup, leftovers):
                return self._use_folder_locked(raw_folder, chosen, current, choice, (cleanup, leftovers))

    def _use_folder_locked(
        self, raw_folder: str, chosen: Path, current: dict, choice: FolderEncryptionChoice,
        guards: Tuple[SwitchCleanup, SwitchLeftovers],
    ) -> FolderSwitchResult:
        cleanup, leftovers = guards
        leftovers.watch_id_file(self._deps.id_store.path)
        settings = HistoryFolderSettings(chosen, self._deps.id_store.load_or_create())
        if self._is_current_setup(current, settings.computer_folder, choice):
            return self._unchanged(current)
        leftovers.target = settings.computer_folder
        plan = _SwitchPlan(current, settings.computer_folder, choice, cleanup, leftovers)
        prepared = self._prepare_key(plan, chosen)
        try:
            self._make_computer_folder(plan)
            outcome = self._copy(plan, prepared, create_missing=False, copy_versions=True)
        except OSError:
            raise HistoryFolderError(cannot_write_message(expand_home(raw_folder))) from None
        encryption = encryption_section(prepared, outcome.reading_settings)
        result = self._switch(plan, folder_config(current, settings, encryption), outcome.report, prepared)
        return replace(result, needs_passphrase_variable=outcome.needs_passphrase_variable)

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
            cleanup = SwitchCleanup(self._deps.load_config)
            leftovers = SwitchLeftovers(cleanup.created)
            with cleaned_up_on_failure(cleanup, leftovers):
                return self._use_default_locked(current, choice, copy_versions, (cleanup, leftovers))

    def _use_default_locked(
        self, current: dict, choice: Optional[FolderEncryptionChoice], copy_versions: bool,
        guards: Tuple[SwitchCleanup, SwitchLeftovers],
    ) -> FolderSwitchResult:
        cleanup, leftovers = guards
        target = self._deps.default_history_path
        if choice is None and self._saves_to(current, target):
            return self._unchanged(current)
        choice = choice or FolderEncryptionChoice(FolderEncryptionMode.PLAIN)
        if self._is_current_setup(current, target, choice):
            return self._unchanged(current)
        if copy_versions:
            require_copyable(current)
        leftovers.target = target
        plan = _SwitchPlan(current, target, choice, cleanup, leftovers)
        prepared = self._prepare_key(plan, None)
        self._watch_history_folder(plan)
        try:
            make_private_dirs(target)
            outcome = self._copy(plan, prepared, create_missing=True, copy_versions=copy_versions)
        except OSError:
            raise HistoryFolderError(cannot_write_message(target)) from None
        encryption = encryption_section(prepared, outcome.reading_settings)
        updated = default_history_config(current, target, encryption)
        result = replace(
            self._switch(plan, updated, outcome.report, prepared),
            needs_passphrase_variable=outcome.needs_passphrase_variable,
        )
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
        """The key for the switch; a key file it makes is removed if the
        switch fails, unless a version encrypted with it is left behind."""
        plan.leftovers.watch_key_file(self._deps.key_setup.tool_key_path)
        return self._deps.key_setup.prepare(plan.choice, chosen_folder)

    @staticmethod
    def _watch_history_folder(plan: _SwitchPlan) -> None:
        """The target and its snapshots folder are removed on failure only
        when this switch made them and they are empty again."""
        plan.cleanup.created.watch_folder(plan.target)
        plan.cleanup.created.watch_folder(plan.target / _SNAPSHOTS_FOLDER)

    @staticmethod
    def _make_computer_folder(plan: _SwitchPlan) -> None:
        """This computer's subfolder counts as made by this switch only when
        its own ``mkdir`` made it: one the sync app brings down meanwhile is
        not this switch's, so the cleanup leaves it."""
        try:
            plan.target.mkdir(mode=PRIVATE_DIR_MODE)
        except FileExistsError:
            if not plan.target.is_dir():
                raise
        else:
            plan.cleanup.created.made_folder(plan.target)
        plan.cleanup.created.watch_folder(plan.target / _SNAPSHOTS_FOLDER)

    def _copy(self, plan: _SwitchPlan, prepared: PreparedKey, create_missing: bool, copy_versions: bool) -> CopyOutcome:
        backup = self._deps.config_backup
        sources = ReadingKeySources(
            self._deps.key_setup.tool_key_path,
            self._deps.cipher_factory,
            environment=self._deps.environment,
            old_configs=backup.all_copies() if backup is not None else (),
        )
        request = CopyRequest(
            plan.current, plan.target, plan.choice, prepared, plan.cleanup.created, create_missing, copy_versions
        )
        return FolderSwitchCopy(self._deps.source_store, self._deps.cipher_factory, sources).run(request)

    def _switch(
        self, plan: _SwitchPlan, updated: dict, report: Optional[CopyReport], prepared: PreparedKey
    ) -> FolderSwitchResult:
        current = plan.current
        backup = self._backup_old_config(current, updated)
        plan.cleanup.writing_config(updated)
        self._deps.save_config(updated)
        plan.cleanup.created.forget()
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

    def _backup_old_config(self, current: dict, updated: dict) -> Optional[Path]:
        """A copy of the old config when it holds what the new one drops: a
        replaced backend's settings, a saved passphrase or another key file."""
        if self._deps.config_backup is None:
            return None
        drops = drops_a_key(current, updated, self._deps.key_setup.tool_key_path)
        if is_automatic_default(current) and not drops:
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
