"""Which pull ``undo`` reverts.

Plain ``undo`` reverts only the most recent pull (restore). When that one
was already undone, it changes nothing and names the newest earlier pull
that still has something to undo, with how to undo it on purpose:
``undo --earlier``. Without that rule a second ``undo`` would quietly revert
an older restore the user had decided to keep.

``--earlier`` reverts the newest pull with something left to undo, however
far back it is. When the most recent pull is not undone yet, that is the
most recent one, the same as plain ``undo``.
"""

from typing import Optional

from claude_cfg.backup_manager import BackupManager, BackupRecord, has_part_to_undo
from claude_cfg.command_wording import CommandWording
from claude_cfg.errors import AlreadyUndoneError, NothingToUndoError
from claude_cfg.program_name import ask_claude_text, command_hint, uses_slash_commands
from claude_cfg.time_display import LocalTimeFormatter

EARLIER_OPTION = "--earlier"


class UndoTargetSelector:
    """Picks the backup ``undo`` works on, or explains why it picks none."""

    def __init__(
        self,
        backups: BackupManager,
        wording: CommandWording,
        time_formatter: Optional[LocalTimeFormatter] = None,
    ) -> None:
        self._backups = backups
        self._wording = wording
        self._time_formatter = time_formatter or LocalTimeFormatter()

    def select(self, earlier: bool = False) -> BackupRecord:
        """The backup to undo. Raises :class:`NothingToUndoError` when there is
        none, and :class:`AlreadyUndoneError` when plain ``undo`` finds the
        most recent pull already undone."""
        try:
            record = self._backups.latest_not_undone() if earlier else self._backups.most_recent()
        except NothingToUndoError:
            raise NothingToUndoError(f"There is no {self._wording.restore_verb} to undo.") from None
        if not earlier and not has_part_to_undo(record):
            raise AlreadyUndoneError(self._already_undone_message(record))
        return record

    def _already_undone_message(self, most_recent: BackupRecord) -> str:
        """A restore that changed nothing leaves no backup, so the newest
        backup is the most recent restore that changed anything."""
        verb = self._wording.restore_verb
        return (
            f"The most recent {verb} that changed anything, {self._describe(most_recent)}, "
            f"was already undone, so nothing was changed. {self._earlier_text()}"
        )

    def _earlier_text(self) -> str:
        """What is left further back, and how to undo it on purpose."""
        verb = self._wording.restore_verb
        try:
            earlier = self._backups.latest_not_undone()
        except NothingToUndoError:
            return f"There is no earlier {verb} left to undo."
        if earlier.manifest is None:
            return (
                "An earlier backup was made by claude-cfg 0.2, so undo cannot revert it. "
                f"Its files are in {earlier.path}."
            )
        state = (
            "has MCP server changes that were not put back yet"
            if earlier.manifest.mcp_undo_pending
            else "has not been undone"
        )
        return f"An earlier {verb}, {self._describe(earlier)}, {state}. {self._how_to_undo_earlier()}"

    def _how_to_undo_earlier(self) -> str:
        arguments = f"undo {EARLIER_OPTION}"
        if uses_slash_commands():
            return ask_claude_text(arguments, f"undo that earlier {self._wording.restore_verb}")
        return f"Run `{command_hint(arguments)}` to undo it."

    def _describe(self, record: BackupRecord) -> str:
        """``of version 3 from 2 hours ago (today 18:11)``."""
        manifest = record.manifest
        text = f"of {self._wording.version_noun(manifest.snapshot_id)}"
        if manifest.created_at:
            text += f" from {self._time_formatter.describe(manifest.created_at)}"
        return text
