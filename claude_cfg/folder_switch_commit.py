"""The last step of a folder switch: writing the config and carrying the sync state.

:class:`FolderSwitchCommit` runs once every check and the copy went through.
It keeps a copy of the old config when the new one drops a key or a backend
from it (:mod:`claude_cfg.config_backup`), tells the switch's cleanup which
config it is about to write, writes it, and then points the saved sync state
at the copy of the version it names, so it stays valid. A setup from nothing
is a fresh start (decision row 37): the sync state an earlier setup left is
always dropped, before the config is written, so the config is the last
thing the setup writes and the next save is a full baseline.
"""

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable, Optional

from claude_cfg.config import is_automatic_default, is_autosave_enabled
from claude_cfg.config_backup import ConfigFileBackup
from claude_cfg.folder_switch_guard import SwitchCleanup
from claude_cfg.folder_switch_result import FolderSwitchResult
from claude_cfg.history_copy import CopyReport
from claude_cfg.history_folder import local_history_path
from claude_cfg.history_folder_config import drops_a_key
from claude_cfg.history_key_setup import PreparedKey
from claude_cfg.sync_state import SyncStateStore


@dataclass(frozen=True)
class SwitchCommitRequest:
    """One switch about to write its config. The configs can hold a saved
    passphrase, so they are never part of a repr."""

    current: dict = field(repr=False)
    updated: dict = field(repr=False)
    prepared: PreparedKey = field(repr=False)
    cleanup: SwitchCleanup = field(repr=False)
    report: Optional[CopyReport] = None
    # False for a setup from nothing: there is no config to keep a copy of,
    # and the sync state an earlier setup left is dropped.
    set_up: bool = True


class FolderSwitchCommit:
    def __init__(
        self,
        save_config: Callable[[dict], None],
        state_store: SyncStateStore,
        tool_key_path: Path,
        config_backup: Optional[ConfigFileBackup] = None,
    ) -> None:
        self._save_config = save_config
        self._state_store = state_store
        self._tool_key_path = tool_key_path
        self._config_backup = config_backup

    def commit(self, request: SwitchCommitRequest) -> FolderSwitchResult:
        current, updated = request.current, request.updated
        backup = self._backup_old_config(current, updated) if request.set_up else None
        if not request.set_up:
            self._state_store.restore(None)
        request.cleanup.writing_config(updated)
        self._save_config(updated)
        request.cleanup.created.forget()
        if request.set_up:
            self._carry_state(request.report)
        prepared = request.prepared
        return FolderSwitchResult(
            history_path=local_history_path(updated),
            unchanged=False,
            encrypted=prepared.key_text is not None,
            autosave_on=is_autosave_enabled(updated),
            previous_history_path=local_history_path(current),
            copy=request.report,
            key_file=prepared.key_file,
            key_created=prepared.created,
            key_copied_from=prepared.copied_from,
            replaced_backend=None if is_automatic_default(current) else str(current.get("storage")),
            config_backup=backup,
        )

    def _backup_old_config(self, current: dict, updated: dict) -> Optional[Path]:
        """A copy of the old config when it holds what the new one drops: a
        replaced backend's settings, a saved passphrase or another key file."""
        if self._config_backup is None:
            return None
        drops = drops_a_key(current, updated, self._tool_key_path)
        if is_automatic_default(current) and not drops:
            return None
        return self._config_backup.save_copy()

    def _carry_state(self, report: Optional[CopyReport]) -> None:
        """Point the saved state at the copy of the version it names, so it
        stays valid. After replacing a shared backend the state is dropped,
        so the first automatic save starts this computer's own history with
        a full baseline."""
        store = self._state_store
        if report is None:
            store.restore(None)
            return
        state = store.load()
        if state is not None and state.snapshot_key in report.key_map:
            store.save(replace(state, snapshot_key=report.key_map[state.snapshot_key]))
