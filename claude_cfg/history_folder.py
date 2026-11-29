"""A history folder the user chose, such as one synced by Google Drive.

Each computer keeps its own history in its own subfolder,
``<chosen folder>/<computer id>/``, with the usual ``index.json`` and
``snapshots/``. The config records both under ``history_folder`` and points
``local.path`` at the subfolder with ``local.create_missing`` false, so a
folder that has gone missing (a sync app that is not running, a disk that is
not plugged in) is reported, never silently created again.

Paths a user types can hold ``~``, spaces, an email address, non-ASCII
letters and a trailing slash (a real Google Drive path looks like
``~/Library/CloudStorage/GoogleDrive-name@example.com/My Drive/Backups``).
They are expanded and checked here; a relative path is refused.
"""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from claude_cfg.computer_id import is_computer_id
from claude_cfg.errors import HistoryFolderError, HistoryFolderUnavailableError
from claude_cfg.history_scan import holds_history
from claude_cfg.paths import claude_dir, config_dir, home_dir

HISTORY_FOLDER_KEY = "history_folder"


@dataclass(frozen=True)
class HistoryFolderSettings:
    """The chosen folder and this computer's subfolder name in it."""

    folder: Path
    computer_id: str

    @property
    def computer_folder(self) -> Path:
        return self.folder / self.computer_id


def history_folder_settings(cfg: dict) -> Optional[HistoryFolderSettings]:
    """The ``history_folder`` section as settings, or None when there is none."""
    section = cfg.get(HISTORY_FOLDER_KEY)
    if not isinstance(section, dict):
        return None
    folder, computer_id = section.get("path"), section.get("computer_id")
    if not isinstance(folder, str) or not isinstance(computer_id, str):
        return None
    return HistoryFolderSettings(Path(folder), computer_id)


def expand_home(raw: str) -> Path:
    """``raw`` with a leading ``~`` replaced by this user's home folder."""
    if raw == "~" or raw.startswith(("~/", "~\\")):
        return home_dir() / raw[2:]
    return Path(os.path.expanduser(raw))


def local_history_path(cfg: dict) -> Optional[Path]:
    """The folder a ``local`` config saves to, or None for another backend."""
    section = cfg.get("local")
    if cfg.get("storage") != "local" or not isinstance(section, dict) or not section.get("path"):
        return None
    return Path(str(section["path"])).expanduser()


def _expanded_absolute(raw: str) -> Path:
    candidate = expand_home(raw)
    if not candidate.is_absolute():
        raise HistoryFolderError(
            f"{raw} is not a full path. Give the folder's full path, such as "
            "~/Library/CloudStorage/GoogleDrive-you@example.com/My Drive/Backups."
        )
    return candidate


def resolve_existing_folder(raw: str) -> Path:
    """``raw`` expanded and resolved; it must be an existing folder. Creates nothing."""
    candidate = _expanded_absolute(raw)
    if not candidate.exists():
        raise HistoryFolderUnavailableError(
            f"The folder {candidate} does not exist. Check the path, and if it is in a synced "
            "folder, check that the sync app is running and signed in. Nothing was created."
        )
    if not candidate.is_dir():
        raise HistoryFolderError(f"{candidate} is not a folder.")
    return candidate.resolve()


def is_same_or_inside(path: Path, base: Path) -> bool:
    """Whether ``path`` is ``base`` or inside it, ignoring case as well, since
    refusing too much is the safe direction on a disk that ignores case."""
    if path == base or path.is_relative_to(base):
        return True
    folded, folded_base = str(path).casefold(), str(base).casefold().rstrip(os.sep)
    return folded == folded_base or folded.startswith(folded_base + os.sep)


def resolve_chosen_folder(raw: str) -> Path:
    """The folder to keep histories in: an existing folder, outside the Claude
    folder and the tool's own folder, and not holding the tool's folder (its
    key file and settings must never be synced)."""
    chosen = resolve_existing_folder(raw)
    for name, protected in (("Claude config folder", claude_dir()), ("tool's own folder", config_dir())):
        if is_same_or_inside(chosen, protected.resolve()):
            raise HistoryFolderError(
                f"{chosen} is inside the {name} ({protected}). Choose a folder outside it."
            )
    tool_folder = config_dir().resolve()
    if is_same_or_inside(tool_folder, chosen):
        raise HistoryFolderError(
            f"The tool's own folder ({tool_folder}) is inside {chosen}, so its key file and "
            "settings would be synced with the history. Choose a folder that does not contain it."
        )
    refuse_computer_history(chosen)
    return chosen


def looks_like_computer_history(folder: Path) -> bool:
    """Named like a computer id (in any letter case, as a disk that ignores
    case keeps what was typed) and holding a history. A folder of the
    user's own can look like this too (``claude-202610``), so ``folder scan``
    only hints at the parent folder for it."""
    return is_computer_id(folder.name.casefold()) and holds_history(folder)


def _has_computer_sibling(folder: Path) -> bool:
    """Whether another folder next to ``folder`` is a computer's history."""
    try:
        siblings = list(folder.parent.iterdir())
    except OSError:
        return False
    own_name = folder.name.casefold()
    return any(sibling.name.casefold() != own_name and looks_like_computer_history(sibling) for sibling in siblings)


def is_computer_subfolder(folder: Path) -> bool:
    """Whether ``folder`` is one computer's subfolder of a chosen folder: named
    like a computer id and holding a history, or, before its first version,
    next to another computer's history. A folder of the user's own that only
    looks like an id (``backup-c0ffee``) and stands alone is not one."""
    if not is_computer_id(folder.name.casefold()):
        return False
    return holds_history(folder) or _has_computer_sibling(folder)


def refuse_computer_history(chosen: Path) -> None:
    """A computer's own subfolder is a history, not a folder to keep histories
    in: a new subfolder would be made inside it. A history at the top of a
    folder made by ``init`` is usually not named like a computer, so it
    passes. The message does not claim to know: a folder of the user's own
    can be named like an id."""
    if is_computer_subfolder(chosen):
        raise HistoryFolderError(
            f"{chosen} looks like the history of one computer, not a folder to keep histories in. "
            f"You probably meant its parent folder, {chosen.parent}. Nothing was changed."
        )


def folder_problem(cfg: dict) -> Optional[str]:
    """Why the chosen history folder cannot be saved to right now, or None.

    None also for a config without a chosen folder. Checks only; never
    creates the folder or the computer's subfolder.
    """
    settings = history_folder_settings(cfg)
    if settings is None:
        return None
    if not settings.folder.is_dir():
        return f"the history folder {settings.folder} is not available"
    if not settings.computer_folder.is_dir():
        return (
            f"this computer's folder {settings.computer_id} is missing from the history "
            f"folder {settings.folder}"
        )
    return None
