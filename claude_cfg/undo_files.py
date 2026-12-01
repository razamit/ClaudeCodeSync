"""Putting the files of one pull back from its backup.

Undo writes back the saved copy of every file the pull overwrote or
deleted, then removes the files the pull created. A file that cannot be
written or removed (a read-only folder, a file in use on Windows) never
stops the run: every other file is still handled, and the ones left are
named in the result.

When a saved copy could not be written, the backup is the only place the
earlier content exists, so the backup is not marked undone and a later undo
tries again (:attr:`claude_cfg.backup_manager.BackupManifest.files_not_put_back`).

A file already in its earlier state (:meth:`UndoFileReverter.is_back_as_before`)
is never written again and never counts as an edit made after the pull.
That covers a retry, which finds the files the first run put back or
removed, and a pull that stopped part way (a failed write, Ctrl-C, a kill),
whose backup still lists every planned write and delete as done.
"""

import shutil
from pathlib import Path

from claude_cfg.backup_manager import BackupManifest, BackupRecord
from claude_cfg.restore_writer import SafeDeleter, write_inside
from claude_cfg.volatile_values import same_apart_from_volatile_values


class UndoFileReverter:
    """Writes saved copies back and removes created files under ``target_dir``.

    The result passed in is anything with the ``restored``, ``removed``,
    ``modes_not_restored``, ``not_removed`` and ``not_put_back`` lists of
    :class:`claude_cfg.undo_manager.UndoResult`.
    """

    def __init__(self, target_dir: Path) -> None:
        self._target_dir = target_dir

    def is_back_as_before(self, record: BackupRecord, manifest: BackupManifest, relative_path: str) -> bool:
        """True when ``relative_path`` is already as it was before the pull:
        a created file that is gone, or a saved file that matches its copy in
        the backup, byte for byte or apart from values Claude Code rewrites
        by itself (:func:`claude_cfg.volatile_values.same_apart_from_volatile_values`)."""
        current = self._target_dir / relative_path
        if relative_path in manifest.created:
            return not still_there(current)
        saved = record.files_dir / relative_path
        try:
            if not (saved.is_file() and current.is_file()):
                return False
            current_bytes, saved_bytes = current.read_bytes(), saved.read_bytes()
        except OSError:
            return False
        return current_bytes == saved_bytes or same_apart_from_volatile_values(
            relative_path, current_bytes, saved_bytes
        )

    def put_back(self, record: BackupRecord, manifest: BackupManifest, result) -> None:
        """Write back every saved copy. A file already back as before is
        left alone."""
        base = self._target_dir.resolve()
        for relative_path in manifest.overwritten + manifest.deleted:
            saved = record.files_dir / relative_path
            if not saved.is_file():
                continue
            if self.is_back_as_before(record, manifest, relative_path):
                continue
            try:
                write_inside(self._target_dir, base, relative_path, saved.read_bytes())
            except OSError:
                result.not_put_back.append(relative_path)
                continue
            if not copy_mode(saved, self._target_dir / relative_path):
                result.modes_not_restored.append(relative_path)
            result.restored.append(relative_path)

    def remove_created(self, manifest: BackupManifest, result) -> None:
        """Remove every file the pull created. One the gate refuses or the
        system keeps is listed in ``not_removed`` while it is still there."""
        # The created files themselves count as roots here, so a file a pull
        # added outside the recorded roots (older snapshots) can still go.
        deleter = SafeDeleter(self._target_dir, manifest.tracked_roots + manifest.created)
        for relative_path in manifest.created:
            if deleter.delete(relative_path):
                result.removed.append(relative_path)
            elif still_there(self._target_dir / relative_path):
                result.not_removed.append(relative_path)


def copy_mode(source: Path, destination: Path) -> bool:
    """Give ``destination`` the permission bits of ``source``. False when the
    file system refused (some network and FUSE mounts do); the bytes are
    already back either way, so undo carries on and reports the file."""
    try:
        shutil.copymode(source, destination)
    except OSError:
        return False
    return True


def still_there(path: Path) -> bool:
    return path.exists() or path.is_symlink()
