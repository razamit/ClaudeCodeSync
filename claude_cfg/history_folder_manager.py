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

On a computer with no config the switch is the setup itself, and a setup
from nothing is a fresh start (decision row 37): nothing is copied from the
tool's own history folder, and the setup does not depend on being able to
read the versions already in the target. ``folder use`` and ``folder
use-default`` both move the earlier versions in the tool's own history
folder aside first (:mod:`claude_cfg.earlier_history_move`, decision row 38).
"""

import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable, Mapping, Optional, Tuple

from claude_cfg.computer_id import ComputerIdStore
from claude_cfg.config import configured_key_file, is_automatic_default, is_autosave_enabled
from claude_cfg.config import is_encryption_enabled
from claude_cfg.config_backup import ConfigFileBackup
from claude_cfg.folder_switch_commit import FolderSwitchCommit, SwitchCommitRequest
from claude_cfg.encryption import PassphraseCipher, SnapshotCipher
from claude_cfg.errors import HistoryFolderError, HistoryFolderUnavailableError
from claude_cfg.exclusive_lock import ExclusiveFileLock
from claude_cfg.folder_switch_copy import CopyOutcome, CopyRequest, FolderSwitchCopy
from claude_cfg.folder_switch_guard import SwitchCleanup, SwitchLock
from claude_cfg.earlier_history import EarlierVersions, count_local_versions
from claude_cfg.earlier_history_move import EarlierHistoryMove, moved_aside_for_setup
from claude_cfg.folder_switch_result import FolderSwitchResult, FreshStart
from claude_cfg.history_copy import CopyReport
from claude_cfg.history_folder import HistoryFolderSettings, expand_home, folder_problem, local_history_path
from claude_cfg.history_folder import resolve_chosen_folder
from claude_cfg.history_folder_config import default_history_config, encryption_section, folder_config
from claude_cfg.history_key_setup import FolderEncryptionChoice, FolderEncryptionMode, HistoryKeySetup
from claude_cfg.history_key_setup import PreparedKey
from claude_cfg.private_file import PRIVATE_DIR_MODE, make_private_folder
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
    # Whether a config is saved. Before setup ``load_config`` gives the
    # default config in memory, and the switch is the setup itself
    # (decision rows 34 and 37).
    is_set_up: Callable[[], bool] = lambda: True
    # Reads only the config on disk, for the cleanup after a failure; None
    # uses ``load_config``.
    read_saved_config: Optional[Callable[[], dict]] = None


@dataclass(frozen=True)
class _SwitchPlan:
    """One switch in progress: the config before it and the history it moves to.
    The config can hold a saved passphrase, so it is never part of a repr."""

    current: dict = field(repr=False)
    target: Path
    choice: FolderEncryptionChoice
    cleanup: SwitchCleanup = field(repr=False)
    leftovers: SwitchLeftovers = field(repr=False)
    # False for a setup from nothing (decision row 37): nothing is copied
    # or opened, and the result says what was left as it was.
    set_up: bool = True
    # Where the versions an earlier setup left in the tool's own history
    # folder were moved aside to.
    earlier: Optional[EarlierVersions] = None


class HistoryFolderManager:
    def __init__(self, dependencies: HistoryFolderDependencies) -> None:
        self._deps = dependencies
        self._lock = SwitchLock(dependencies.switch_lock)
        self._commit = FolderSwitchCommit(
            dependencies.save_config,
            dependencies.state_store,
            dependencies.key_setup.tool_key_path,
            dependencies.config_backup,
        )

    def use_folder(
        self, raw_folder: str, choice: FolderEncryptionChoice, replace_backend: bool = False
    ) -> FolderSwitchResult:
        """Keep this computer's history in its own subfolder of ``raw_folder``."""
        chosen = resolve_chosen_folder(raw_folder)
        with self._lock.held():
            current = self._deps.load_config()
            require_switchable(current, replace_backend)
            cleanup = self._new_cleanup()
            leftovers = SwitchLeftovers(cleanup.created, chosen)
            with moved_aside_for_setup(self._earlier_move()) as moved:
                with cleaned_up_on_failure(cleanup, leftovers):
                    return self._use_folder_locked(raw_folder, chosen, current, choice, (cleanup, leftovers, moved))

    def _use_folder_locked(
        self, raw_folder: str, chosen: Path, current: dict, choice: FolderEncryptionChoice,
        guards: Tuple[SwitchCleanup, SwitchLeftovers, Optional[EarlierVersions]],
    ) -> FolderSwitchResult:
        cleanup, leftovers, moved = guards
        set_up = self._deps.is_set_up()
        leftovers.watch_id_file(self._deps.id_store.path)
        settings = HistoryFolderSettings(chosen, self._deps.id_store.load_or_create())
        if self._is_current_setup(current, settings.computer_folder, choice):
            return self._unchanged(current)
        leftovers.target = settings.computer_folder
        plan = _SwitchPlan(current, settings.computer_folder, choice, cleanup, leftovers, set_up, moved)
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
            cleanup = self._new_cleanup()
            leftovers = SwitchLeftovers(cleanup.created)
            with moved_aside_for_setup(self._earlier_move()) as moved:
                with cleaned_up_on_failure(cleanup, leftovers):
                    return self._use_default_locked(current, moved, choice, copy_versions, (cleanup, leftovers))

    def _earlier_move(self) -> Optional[EarlierHistoryMove]:
        """Before setup, what moves the earlier versions aside; None after it."""
        if self._deps.is_set_up():
            return None
        return EarlierHistoryMove(self._deps.default_history_path, self._deps.is_set_up)

    def _use_default_locked(
        self, current: dict, moved: Optional[EarlierVersions], choice: Optional[FolderEncryptionChoice],
        copy_versions: bool, guards: Tuple[SwitchCleanup, SwitchLeftovers],
    ) -> FolderSwitchResult:
        cleanup, leftovers = guards
        target, set_up = self._deps.default_history_path, self._deps.is_set_up()
        if set_up and choice is None and self._saves_to(current, target):
            return self._unchanged(current)
        choice = choice or FolderEncryptionChoice(FolderEncryptionMode.PLAIN)
        if set_up and self._is_current_setup(current, target, choice):
            return self._unchanged(current)
        if set_up and copy_versions:
            require_copyable(current)
        leftovers.target = target
        plan = _SwitchPlan(current, target, choice, cleanup, leftovers, set_up, moved)
        prepared = self._prepare_key(plan, None)
        self._watch_history_folder(plan)
        try:
            make_private_folder(target)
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
        if copy_versions or not set_up or left_behind in (None, target):
            return result
        return replace(result, not_copied_from=left_behind)

    def _new_cleanup(self) -> SwitchCleanup:
        return SwitchCleanup(self._deps.read_saved_config or self._deps.load_config)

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
        if not plan.set_up:
            return CopyOutcome(None)  # a fresh start: nothing is copied or opened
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
        fresh_start = None
        if not plan.set_up:
            fresh_start = FreshStart(count_local_versions(plan.target), plan.earlier)
        result = self._commit.commit(
            SwitchCommitRequest(plan.current, updated, prepared, plan.cleanup, report, plan.set_up)
        )
        return replace(result, fresh_start=fresh_start)
