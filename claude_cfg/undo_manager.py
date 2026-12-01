"""Reverting the most recent pull from its backup.

Which pull that is, and what ``--earlier`` changes, is decided in
:mod:`claude_cfg.undo_selection`.

When the pull changed MCP servers, the ``claude mcp`` preflight runs before
anything is touched, and a failing preflight refuses the whole undo. With
``files_only`` the files are put back and the MCP part stays pending in the
backup, so a later undo from a normal terminal finishes it.

A file that cannot be written back or removed never stops the run (see
:mod:`claude_cfg.undo_files`). When a saved file could not be written back,
the backup stays not undone and the sync state is left for the run that
finishes, so running undo again picks up where this one stopped.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from claude_cfg.backup_manager import BackupManager, BackupManifest, BackupRecord
from claude_cfg.command_wording import CommandWording, wording_for
from claude_cfg.content_hashing import file_sha256
from claude_cfg.errors import (
    LegacyBackupError,
    McpUndoBlockedError,
    NothingToUndoError,
    UndoConflictError,
    UndoTargetMismatchError,
)
from claude_cfg.mcp_server_sync import McpApplyResult, McpServerSyncManager
from claude_cfg.program_name import (
    ask_claude_phrase,
    ask_claude_text,
    command_hint,
    terminal_command_hint,
    uses_slash_commands,
)
from claude_cfg.sync_state import SyncStateStore
from claude_cfg.undo_files import UndoFileReverter
from claude_cfg.undo_selection import UndoTargetSelector
from claude_cfg.volatile_values import stable_values_hash


def force_undo_text() -> str:
    """How to undo anyway when files changed after the pull."""
    if uses_slash_commands():
        return ask_claude_text("undo --force", "undo it anyway and replace those edits")
    return f"Run `{command_hint('undo --force')}` to revert them anyway."


def files_only_undo_text() -> str:
    """The two ways on when MCP servers cannot be put back here."""
    terminal = f"Run `{terminal_command_hint('undo')}` from a normal terminal"
    if uses_slash_commands():
        request = "put the files back now and the MCP servers later"
        return f"{terminal}, or {ask_claude_phrase('undo --files-only', request)}."
    return (
        f"{terminal}, or `{command_hint('undo --files-only')}` to put the files back now "
        "and the MCP servers later."
    )


@dataclass
class UndoResult:
    backup_dir: Path
    snapshot_id: int
    snapshot_key: str
    restored: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    overridden_changes: list[str] = field(default_factory=list)
    mcp_result: Optional[McpApplyResult] = None
    state_restored: bool = False
    mcp_left_pending: bool = False
    files_already_undone: bool = False
    # A partial pull (--only) never changed the sync state, so undo leaves it.
    partial: bool = False
    restored_at: Optional[str] = None
    # The pull never changed the sync state (partial, or from another history).
    sync_state_untouched: bool = False
    # Put-back files whose earlier permissions could not be set again.
    modes_not_restored: list[str] = field(default_factory=list)
    # Files the pull created that undo could not remove; they are still there.
    not_removed: list[str] = field(default_factory=list)
    # Saved files undo could not write back. The backup stays not undone,
    # so the next undo tries them again.
    not_put_back: list[str] = field(default_factory=list)


class UndoManager:
    """Puts files and sync state back to how they were before a pull."""

    def __init__(
        self,
        backups: BackupManager,
        target_dir: Path,
        state_store: SyncStateStore,
        mcp_manager: Optional[McpServerSyncManager] = None,
        wording: Optional[CommandWording] = None,
    ) -> None:
        self._backups = backups
        self._target_dir = target_dir
        self._state_store = state_store
        self._mcp_manager = mcp_manager
        self._wording = wording or wording_for(None)
        self._selector = UndoTargetSelector(backups, self._wording)
        self._files = UndoFileReverter(target_dir)

    def undo(self, force: bool = False, files_only: bool = False, earlier: bool = False) -> UndoResult:
        """Revert the most recent pull, or with ``earlier`` the newest pull
        that has something left to undo (see :mod:`claude_cfg.undo_selection`).

        Raises :class:`AlreadyUndoneError` when the most recent pull was
        already undone and ``earlier`` is not set,
        :class:`UndoConflictError` when a file changed after the pull,
        unless ``force`` is set, :class:`McpUndoBlockedError` when MCP servers
        need putting back and cannot be here, unless ``files_only`` is set,
        and :class:`LegacyBackupError` for a backup made by claude-cfg 0.2.
        """
        record = self._selector.select(earlier)
        manifest = self._require_manifest(record)
        self._require_same_target(manifest)
        if manifest.mcp_undo_pending:
            return self._finish_mcp_part(record, manifest, files_only)
        revert_mcp = manifest.has_mcp_changes and not files_only and manifest.mcp_reverted_at is None
        if revert_mcp:
            self._require_mcp_ready()
        changed = self.changed_since_pull(manifest, record)
        if changed and not force:
            raise UndoConflictError(
                f"These files changed after the {self._wording.restore_verb}, so undo "
                f"stopped to keep your edits. {force_undo_text()}",
                changed,
            )
        result = self._new_result(record, manifest)
        result.overridden_changes = changed
        self._files.put_back(record, manifest, result)
        self._files.remove_created(manifest, result)
        if revert_mcp:
            self._revert_mcp_servers(manifest, result)
        self._record_outcome(record, manifest, result, revert_mcp)
        return result

    def _record_outcome(
        self, record: BackupRecord, manifest: BackupManifest, result: UndoResult, reverted_mcp: bool
    ) -> None:
        """Mark the backup undone and put the sync state back, or, when a
        saved file could not be written, keep the backup for a retry and
        leave the sync state for the run that finishes."""
        mcp_done = not manifest.has_mcp_changes or reverted_mcp or manifest.mcp_reverted_at is not None
        result.mcp_left_pending = not mcp_done
        if result.not_put_back:
            self._backups.mark_unfinished(record, result.not_put_back, mcp_reverted=reverted_mcp)
            return
        result.state_restored = self._restore_state_if_current(manifest)
        self._backups.mark_undone(record, mcp_reverted=mcp_done)

    def _finish_mcp_part(
        self, record: BackupRecord, manifest: BackupManifest, files_only: bool
    ) -> UndoResult:
        """Put back the MCP servers of a pull whose files were already put back."""
        if files_only:
            raise NothingToUndoError(
                "The files of the last pull were already put back; only its MCP server "
                f"changes are left. Run `{terminal_command_hint('undo')}` without --files-only from a "
                "normal terminal to put them back."
            )
        self._require_mcp_ready()
        result = self._new_result(record, manifest)
        result.files_already_undone = True
        self._revert_mcp_servers(manifest, result)
        self._backups.mark_mcp_reverted(record)
        return result

    @staticmethod
    def _new_result(record: BackupRecord, manifest: BackupManifest) -> UndoResult:
        return UndoResult(
            record.path,
            manifest.snapshot_id,
            manifest.snapshot_key,
            partial=manifest.partial,
            restored_at=manifest.created_at,
            sync_state_untouched=manifest.left_sync_state,
        )

    def _require_mcp_ready(self) -> None:
        problem = (
            self._mcp_manager.preflight_problem()
            if self._mcp_manager is not None
            else "MCP server changes cannot be applied in this context"
        )
        if problem is not None:
            raise McpUndoBlockedError(
                "This pull also changed MCP servers, and they cannot be put back here: "
                f"{problem}. Nothing was changed. {files_only_undo_text()}"
            )

    def _require_same_target(self, manifest: BackupManifest) -> None:
        """Refuse to undo a pull made into another Claude folder, such as one
        a different ``CLAUDE_CONFIG_DIR`` pointed at."""
        current = self._target_dir.resolve()
        if manifest.target_dir is not None and Path(manifest.target_dir) != current:
            raise UndoTargetMismatchError(
                f"The last pull restored into {manifest.target_dir}, but this command "
                f"would undo it in {current}. Set CLAUDE_CONFIG_DIR to match the pull "
                "and run undo again."
            )

    def _restore_state_if_current(self, manifest: BackupManifest) -> bool:
        """Put the earlier sync state back only while the state still points
        at the snapshot this pull restored. A later push or pull moved it on,
        and rewinding past that would hide it. A partial pull never changed
        the state, and neither did a pull from another history, so there is
        nothing to put back."""
        if manifest.left_sync_state:
            return False
        current = self._state_store.load()
        if current is None or current.snapshot_key != manifest.snapshot_key:
            return False
        self._state_store.restore(manifest.previous_state)
        return True

    def changed_since_pull(
        self, manifest: BackupManifest, record: Optional[BackupRecord] = None
    ) -> list[str]:
        """Files whose current bytes are not what the pull left behind.

        A file whose bytes differ only in values Claude Code rewrites by
        itself (a marketplace's ``lastUpdated`` after a restart) counts as
        unchanged when the backup recorded its stable-values hash. Older
        backups have none, so only the bytes decide there. With a ``record``,
        a file already as it was before the pull is not a change: one an
        earlier undo that could not finish put back or removed, or one a
        pull that stopped part way never reached.
        """
        changed = [
            relative_path
            for relative_path in manifest.created + manifest.overwritten
            if file_sha256(self._target_dir / relative_path)
            != manifest.written_hashes.get(relative_path)
            and not self._only_volatile_values_changed(manifest, relative_path)
        ]
        changed += [p for p in manifest.deleted if (self._target_dir / p).exists()]
        if record is not None:
            changed = [
                p for p in changed if not self._files.is_back_as_before(record, manifest, p)
            ]
        return sorted(changed)

    def _only_volatile_values_changed(self, manifest: BackupManifest, relative_path: str) -> bool:
        recorded = manifest.written_stable_hashes
        if not isinstance(recorded, dict) or not isinstance(recorded.get(relative_path), str):
            return False
        try:
            current = (self._target_dir / relative_path).read_bytes()
        except OSError:
            return False
        return stable_values_hash(relative_path, current) == recorded[relative_path]

    @staticmethod
    def _require_manifest(record: BackupRecord) -> BackupManifest:
        if record.manifest is None:
            raise LegacyBackupError(
                "The newest backup was made by claude-cfg 0.2 and has no record of "
                "what the pull changed, so it cannot be undone automatically. Its "
                f"files are in {record.path}; copy back what you need by hand."
            )
        return record.manifest

    def _revert_mcp_servers(self, manifest: BackupManifest, result: UndoResult) -> None:
        record = manifest.mcp_record
        if record is not None and self._mcp_manager is not None:
            result.mcp_result = self._mcp_manager.revert(record)
