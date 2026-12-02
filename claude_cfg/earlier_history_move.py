"""Moving the earlier versions aside when the plugin's own folder is set up from nothing.

A setup from nothing is a fresh start (decision row 37). When ``folder
use-default`` or ``folder use`` finds versions an earlier setup left in the
tool's own history folder, or finds that folder there but cannot list it
(decision row 38), :class:`EarlierHistoryMove` renames that folder beside
itself to ``history-earlier-<date>-<time>``, so no earlier version is
left in that folder after any setup and the old history stays whole, still
readable with ``--from``. Nothing inside it is opened, so no key, passphrase or damaged
file can block the setup.

If the rename fails, the setup is refused and nothing is changed. If the
setup fails after the rename, :func:`moved_aside_for_setup` puts the folder
back, after the switch has removed what it made. It is not put back once a
config exists, since the setup then went through; the error then says where
the earlier versions are.
"""

import os
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Iterator, Optional

from claude_cfg.earlier_history import EarlierVersions, find_earlier_versions
from claude_cfg.errors import HistoryFolderError
from claude_cfg.switch_leftovers import failure_with_note

EARLIER_FOLDER_PREFIX = "-earlier-"


def _rename(source: Path, destination: Path) -> None:
    os.rename(source, destination)


def cannot_move_message(folder: Path, error: OSError) -> str:
    reason = error.strerror or type(error).__name__
    return (
        f"The earlier versions in {folder} could not be moved aside to start a new history "
        f"({reason}). Nothing was changed."
    )


class EarlierHistoryMove:
    """``folder`` is the tool's own history folder. ``now`` gives the time
    the new name carries; ``set_up`` says whether a config exists."""

    def __init__(
        self,
        folder: Path,
        set_up: Callable[[], bool],
        now: Callable[[], datetime] = datetime.now,
        rename: Callable[[Path, Path], None] = _rename,
    ) -> None:
        self._folder = folder
        self._set_up = set_up
        self._now = now
        self._rename = rename

    def free_name(self) -> Path:
        """``history-earlier-<YYYYMMDD-HHMMSS>`` beside the folder. When that
        name is taken, the time is moved on a second at a time, so the name
        keeps its shape: ``folder scan`` of the tool's folder lists a folder
        named so as one history, which the restore choice of setup offers."""
        moment = self._now()
        while True:
            name = f"{self._folder.name}{EARLIER_FOLDER_PREFIX}{moment.strftime('%Y%m%d-%H%M%S')}"
            candidate = self._folder.with_name(name)
            if not os.path.lexists(candidate):
                return candidate
            moment += timedelta(seconds=1)

    def move_aside(self) -> Optional[EarlierVersions]:
        """Rename the folder when it holds versions. Returns where they are
        now, or None when there was nothing to move."""
        found = find_earlier_versions(self._folder)
        if found is None:
            return None
        destination = self.free_name()
        try:
            self._rename(self._folder, destination)
        except OSError as error:
            raise HistoryFolderError(cannot_move_message(self._folder, error)) from None
        return EarlierVersions(destination, found.count)

    def put_back(self, moved: EarlierVersions) -> bool:
        """Rename the moved folder back. False when it stays where it was
        moved: the rename failed, or a config exists, so the setup went
        through and the new history stays in the folder."""
        if self._set_up():
            return False
        try:
            if self._folder.is_dir():
                self._folder.rmdir()  # only an empty folder the setup made
            self._rename(moved.path, self._folder)
        except OSError:
            return False
        return True


@contextmanager
def moved_aside_for_setup(move: Optional[EarlierHistoryMove]) -> Iterator[Optional[EarlierVersions]]:
    """Move the earlier versions aside for the setup run inside, and put
    them back if it fails. ``move`` None (a computer that is set up) moves
    nothing."""
    moved = move.move_aside() if move is not None else None
    try:
        yield moved
    except BaseException as failure:
        if moved is None or move is None or move.put_back(moved):
            raise
        note = f"The earlier versions are in {moved.path}."
        noted = failure_with_note(failure, note)
        if noted is failure:
            raise
        raise noted from failure
