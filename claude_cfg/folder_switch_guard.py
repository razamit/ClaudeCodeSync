"""What keeps a folder switch from running twice at once or leaving files behind.

:class:`SwitchLock` holds the auto-save lock for the whole switch, so an
automatic save never writes into the history while its versions are being
copied and the config is changed. :class:`CreatedPaths` remembers the files
a switch makes before it changes the config (the key file, this computer's
id file, a new subfolder) and removes them again when the switch fails, so a
retry starts from the same place. A path that existed before the switch is
never removed.
"""

import shutil
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, List, Optional, Tuple

from claude_cfg.errors import HistoryFolderError
from claude_cfg.exclusive_lock import ExclusiveFileLock

SWITCH_BUSY_MESSAGE = (
    "An automatic save or another folder change is running on this computer right now. "
    "Try again in a moment. Nothing was changed."
)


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


class CreatedPaths:
    """Paths watched before a switch may create them, removed on failure."""

    def __init__(self) -> None:
        self._watched: List[Tuple[Path, bool]] = []

    def watch(self, path: Path) -> bool:
        """Remember whether ``path`` exists now. True when it does not, so
        this switch would be the one that creates it."""
        is_new = not path.exists()
        self._watched.append((path, not is_new))
        return is_new

    def forget(self) -> None:
        """The switch went through: everything it made stays."""
        self._watched.clear()

    def remove_new(self) -> None:
        """Remove each watched path that did not exist before and does now.
        Best effort: a path that cannot be removed is left as it is."""
        for path, existed in reversed(self._watched):
            if existed or not path.exists():
                continue
            try:
                if path.is_dir():
                    shutil.rmtree(path)
                else:
                    path.unlink()
            except OSError:
                continue
        self._watched.clear()
