"""What a failed folder switch left behind, and the two files kept for it.

A switch that fails removes what it made (:mod:`claude_cfg.folder_switch_guard`).
When that cleanup cannot remove everything, because the sync app holds a
file, the folder went read-only, or the chosen folder cannot be reached at
all, two files the switch made stay as well:

- this computer's id file, unless the chosen folder is reachable and the
  switch's subfolder is gone. A new id on the retry would leave the
  subfolder behind as an orphan that ``folder scan`` lists as another
  computer, possibly holding a copy without encryption although the user
  chose encryption. With the same id the retry uses that subfolder again.
- the tool's key file, when a version encrypted with it may still be
  there. Without it that version is unreadable and blocks the retry.

The error line then says where the leftovers are, one sentence each.
"""

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from claude_cfg.errors import ClaudeCfgError, HistoryFolderError
from claude_cfg.folder_switch_guard import CreatedPaths, SwitchCleanup
from claude_cfg.snapshot_keys import ENCRYPTED_EXTENSION


class SwitchLeftovers:
    """Decides what a failed switch keeps, and says what it left behind.

    ``chosen`` is the chosen folder of ``folder use``; None for the default
    folder, which is on this disk and always reachable. ``target`` is set
    once the switch knows the history folder it writes to.
    """

    def __init__(self, created: CreatedPaths, chosen: Optional[Path] = None) -> None:
        self._created = created
        self._chosen = chosen
        self.target: Optional[Path] = None
        self._key_file: Optional[Path] = None

    def __repr__(self) -> str:
        return "SwitchLeftovers()"

    def watch_id_file(self, path: Path) -> None:
        self._created.watch(path, keep_when=self._id_file_needed)

    def watch_key_file(self, path: Path) -> None:
        self._key_file = path
        self._created.watch(path, keep_when=self._key_file_needed)

    def _chosen_reachable(self) -> bool:
        return self._chosen is None or self._chosen.is_dir()

    def _id_file_needed(self) -> bool:
        if not self._chosen_reachable():
            return True
        return self.target is not None and _still_there(self.target)

    def _key_file_needed(self) -> bool:
        encrypted = [path for path in self._created.written_files() if path.name.endswith(ENCRYPTED_EXTENSION)]
        if not encrypted:
            return False
        if not self._chosen_reachable():
            return True
        return any(path in self._created.stayed for path in encrypted)

    def noted(self, failure: BaseException) -> BaseException:
        """``failure``, with what was left behind added to its message."""
        note = self.note()
        return failure if note is None else failure_with_note(failure, note)

    def note(self) -> Optional[str]:
        """The sentences to add to the error line after the cleanup, or None
        when nothing was left behind."""
        sentences = [self._where_note()]
        if self._key_file is not None and self._key_file in self._created.kept:
            sentences.append(f"The key file {self._key_file} was kept, because those files are encrypted with it.")
        found = [sentence for sentence in sentences if sentence]
        return " ".join(found) if found else None

    def _where_note(self) -> Optional[str]:
        created = self._created
        stayed_files = [path for path in created.stayed if path in created.wrote]
        stayed_folders = [path for path in created.stayed if path not in created.wrote and path.is_dir()]
        if stayed_files:
            where = self.target or stayed_files[0].parent
            return f"Some files this attempt wrote could not be removed and are still in {where}."
        if stayed_folders:
            return f"The folder this attempt made could not be removed and is still at {stayed_folders[-1]}."
        if created.wrote and not self._chosen_reachable():
            return f"{self._chosen} could not be reached, so files this attempt wrote may still be in {self.target}."
        return None


def _still_there(path: Path) -> bool:
    """Whether ``path`` exists; True when that cannot be told."""
    try:
        os.lstat(path)
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return True


def failure_with_note(failure: BaseException, note: str) -> BaseException:
    """``failure`` with ``note`` added to its message. An interrupt is left
    as it is; an unexpected error keeps its type name, as the CLI shows it."""
    if isinstance(failure, ClaudeCfgError):
        try:
            return type(failure)(f"{failure} {note}")
        except TypeError:
            return HistoryFolderError(f"{failure} {note}")
    if isinstance(failure, Exception):
        message = str(failure)
        shown = f"{type(failure).__name__}: {message}" if message else type(failure).__name__
        return HistoryFolderError(f"{shown} {note}")
    return failure


@contextmanager
def cleaned_up_on_failure(cleanup: SwitchCleanup, leftovers: SwitchLeftovers) -> Iterator[None]:
    """Run a switch; on any failure remove what it made, then raise the
    failure with what was left behind added to its message."""
    try:
        yield
    except BaseException as failure:
        cleanup.after_failure()
        noted = leftovers.noted(failure)
        if noted is failure:
            raise
        raise noted from failure
