"""What keeps a folder switch from running twice at once or leaving files behind.

:class:`SwitchLock` holds the auto-save lock for the whole switch, so an
automatic save never writes into the history while its versions are being
copied and the config is changed. :class:`CreatedPaths` remembers what a
switch makes before it changes the config and removes exactly that again
when the switch fails, so a retry starts from the same place:

- a file it watched (the key file, this computer's id file) is removed only
  when it did not exist before, and not when its ``keep_when`` says what
  was left behind still needs it;
- a file the copy reports it wrote (a version file, a new ``index.json``) is
  removed;
- a folder it made, or watched and found missing (this computer's subfolder
  and its ``snapshots/``), is removed only when it is empty by then, and
  only with ``rmdir``.

What could not be removed and what was kept on purpose stay listed in
:attr:`CreatedPaths.stayed` and :attr:`CreatedPaths.kept`, so the error can
name them.

Nothing is ever removed recursively. A subfolder in a synced folder can
receive versions from the sync app while the switch runs, and removing
those would remove them everywhere the folder syncs to.
:class:`SwitchCleanup` skips the removal when the config on disk is already
the one the switch writes, so an interrupt that lands after the config was
written never removes what it names.
"""

import copy
import json
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator, List, Optional

from claude_cfg.errors import HistoryFolderError
from claude_cfg.exclusive_lock import ExclusiveFileLock

SWITCH_BUSY_MESSAGE = (
    "An automatic save or another folder change is running on this computer right now. "
    "Try again in a moment. Nothing was changed."
)

_FILE, _WRITTEN, _FOLDER = "file", "written", "folder"


class SwitchLock:
    """Holds ``lock`` while a switch runs; no lock means no locking."""

    def __init__(self, lock: Optional[ExclusiveFileLock]) -> None:
        self._lock = lock

    @contextmanager
    def held(self) -> Iterator[None]:
        if self._lock is None:
            yield
            return
        if not self._lock.try_acquire():
            raise HistoryFolderError(SWITCH_BUSY_MESSAGE)
        try:
            yield
        finally:
            self._lock.release()


@dataclass(frozen=True)
class _Entry:
    kind: str
    path: Path
    existed: bool
    # Asked at cleanup time: True keeps this file although the switch made it.
    keep_when: Optional[Callable[[], bool]] = None


class CreatedPaths:
    """Paths a switch may create, removed again on failure, newest first."""

    def __init__(self) -> None:
        self._entries: List[_Entry] = []
        # After remove_new: the files the switch wrote, what could not be
        # removed, and what was kept on purpose.
        self.wrote: List[Path] = []
        self.stayed: List[Path] = []
        self.kept: List[Path] = []

    def watch(self, path: Path, keep_when: Optional[Callable[[], bool]] = None) -> bool:
        """Remember whether the file ``path`` exists now. True when it does
        not, so this switch would be the one that creates it. ``keep_when``
        is asked before removing it, after everything newer was removed."""
        return self._remember(_FILE, path, keep_when)

    def watch_folder(self, path: Path) -> bool:
        """Like :meth:`watch` for a folder, which is only ever removed empty."""
        return self._remember(_FOLDER, path, None)

    def made_folder(self, path: Path) -> None:
        """This switch's own ``mkdir`` made the folder ``path``."""
        self._entries.append(_Entry(_FOLDER, path, False))

    def written(self, path: Path) -> None:
        """This switch wrote the file ``path``, which did not exist before."""
        self._entries.append(_Entry(_WRITTEN, path, False))

    def written_files(self) -> List[Path]:
        return [entry.path for entry in self._entries if entry.kind == _WRITTEN]

    def _remember(self, kind: str, path: Path, keep_when: Optional[Callable[[], bool]]) -> bool:
        is_new = not path.exists()
        self._entries.append(_Entry(kind, path, not is_new, keep_when))
        return is_new

    def forget(self) -> None:
        """The switch went through: everything it made stays."""
        self._entries.clear()

    def remove_new(self) -> None:
        """Remove what this switch made, newest first. Best effort: a path
        that cannot be removed, or a folder that is not empty, stays."""
        self.wrote, self.stayed, self.kept = self.written_files(), [], []
        for entry in reversed(self._entries):
            if entry.existed:
                continue
            if _keeps(entry):
                self.kept.append(entry.path)
            elif not _remove(entry):
                self.stayed.append(entry.path)
        self._entries.clear()


def _keeps(entry: _Entry) -> bool:
    """Whether ``entry`` is kept on purpose. A check that fails keeps it:
    when unsure, nothing is removed."""
    if entry.keep_when is None:
        return False
    try:
        return entry.keep_when()
    except Exception:  # noqa: BLE001 - unsure means keep
        return True


def _remove(entry: _Entry) -> bool:
    """Remove one path, a folder only when empty. False when it is still there."""
    path = entry.path
    try:
        if entry.kind == _FOLDER:
            if path.is_dir():
                path.rmdir()
        elif path.is_file() or path.is_symlink():
            path.unlink()
    except OSError:
        return False
    return True


def _as_saved(config: dict) -> dict:
    """``config`` as it reads back from the file."""
    return json.loads(json.dumps(config))


class SwitchCleanup:
    """What a switch made, and the config it is about to write.

    ``load_config`` reads the config on disk. A config that cannot be read
    after the write started leaves everything in place: when it is unclear
    whether the switch went through, nothing is removed.
    """

    def __init__(self, load_config: Callable[[], dict]) -> None:
        self.created = CreatedPaths()
        self._load_config = load_config
        self._config_to_write: Optional[dict] = None

    def __repr__(self) -> str:
        return "SwitchCleanup()"

    def writing_config(self, updated: dict) -> None:
        """Call just before the config is written."""
        self._config_to_write = _as_saved(copy.deepcopy(updated))

    def after_failure(self) -> None:
        if self._config_to_write is not None and self._config_may_be_written():
            self.created.forget()
            return
        self.created.remove_new()

    def _config_may_be_written(self) -> bool:
        try:
            return self._load_config() == self._config_to_write
        except FileNotFoundError:
            return False  # the config is written in one step, so none means not written
        except Exception:  # noqa: BLE001 - unsure means keep everything
            return True
