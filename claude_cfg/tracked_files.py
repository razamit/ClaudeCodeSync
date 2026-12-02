"""The tracked list: which roots under ~/.claude a snapshot covers.

A tracked root is a posix path relative to ~/.claude. A trailing ``/`` marks
a folder, but a root without one is also walked when it is a folder on disk.
Push, restore planning and status all list files through
:func:`list_tracked_files`, so they agree on what "the tracked files" are.
"""

import os
import re
from pathlib import Path, PurePosixPath
from typing import Iterable, Optional

from claude_cfg.exclusion_filter import is_excluded, is_excluded_folder
from claude_cfg.file_references import expand_referenced_files
from claude_cfg.path_identity import path_identity
from claude_cfg.snapshot_names import running_on_windows, windows_cannot_hold

# Following references from tracked files lives in claude_cfg.file_references;
# the name stays importable from here for existing callers.
__all__ = [
    "expand_referenced_files",
    "is_root",
    "is_strictly_inside",
    "is_under_roots",
    "list_tracked_files",
    "names_windows_cannot_hold",
    "normalize_root",
    "safe_roots",
    "shared_roots",
]


def normalize_root(entry: str) -> Optional[str]:
    """A tracked entry as a clean relative posix path, or None when unsafe.

    Absolute paths, ``..`` segments and the whole .claude folder itself are
    refused, so a tracked list read from a snapshot can never point a restore
    or a delete outside ~/.claude.
    """
    cleaned = entry.replace("\\", "/").strip().rstrip("/")
    if not cleaned or cleaned.startswith("/") or re.match(r"^[A-Za-z]:", cleaned):
        return None
    parts = [part for part in PurePosixPath(cleaned).parts if part != "."]
    if not parts or ".." in parts:
        return None
    return "/".join(parts)


def safe_roots(tracked: Iterable[str]) -> list[str]:
    """Normalized tracked roots with unsafe entries and duplicates dropped.

    Two spellings of one root (``Skills`` and ``skills/``) count as one.
    """
    roots: list[str] = []
    seen: set[str] = set()
    for entry in tracked:
        root = normalize_root(entry)
        if root is not None and path_identity(root) not in seen:
            seen.add(path_identity(root))
            roots.append(root)
    return roots


def shared_roots(snapshot_roots: Iterable[str], local_roots: Iterable[str]) -> list[str]:
    """The snapshot's roots that this machine also tracks.

    An exact pull only deletes inside these, so a snapshot cannot widen what
    gets deleted by listing extra roots of its own.
    """
    local_identities = {path_identity(root) for root in safe_roots(local_roots)}
    return [root for root in safe_roots(snapshot_roots) if path_identity(root) in local_identities]


def is_under_roots(relative_path: str, roots: Iterable[str]) -> bool:
    identity = path_identity(relative_path)
    return any(
        identity == root_identity or identity.startswith(root_identity + "/")
        for root_identity in (path_identity(root) for root in roots)
    )


def is_strictly_inside(relative_path: str, roots: Iterable[str]) -> bool:
    """True when the path is inside one of ``roots`` as a folder, never when
    it is the root itself."""
    identity = path_identity(relative_path)
    return any(identity.startswith(path_identity(root) + "/") for root in roots)


def is_root(relative_path: str, roots: Iterable[str]) -> bool:
    identity = path_identity(relative_path)
    return any(identity == path_identity(root) for root in roots)


def list_tracked_files(
    tracked: Iterable[str], claude_dir: Path, windows: Optional[bool] = None
) -> list[str]:
    """Every file under the tracked roots that passes the exclusion filter.

    Sorted, posix, relative to ``claude_dir``. Symlinked folders inside a root
    are not descended into, the same as the walk push has always done. On
    Windows (or with ``windows``) a file whose name Windows cannot hold in a
    version (:func:`claude_cfg.snapshot_names.windows_cannot_hold`, such as
    ``aux.md``) is left out, so save never stores a name that would make
    the version impossible to open there; :func:`names_windows_cannot_hold`
    lists them.
    """
    windows = running_on_windows() if windows is None else windows
    return [
        relative
        for relative in _files_under_roots(tracked, claude_dir)
        if not (windows and windows_cannot_hold(relative))
    ]


def names_windows_cannot_hold(
    tracked: Iterable[str], claude_dir: Path, windows: Optional[bool] = None
) -> list[str]:
    """The tracked files :func:`list_tracked_files` leaves out for their name.
    Empty unless this is Windows or ``windows`` says so."""
    windows = running_on_windows() if windows is None else windows
    if not windows:
        return []
    return [relative for relative in _files_under_roots(tracked, claude_dir) if windows_cannot_hold(relative)]


def _files_under_roots(tracked: Iterable[str], claude_dir: Path) -> list[str]:
    found: set[str] = set()
    for root in safe_roots(tracked):
        root_path = claude_dir / root
        if root_path.is_dir():
            found.update(_walk_folder(root_path, claude_dir))
        elif root_path.is_file():
            found.add(root)
    return sorted(relative for relative in found if not is_excluded(relative))


def _walk_folder(folder: Path, claude_dir: Path) -> set[str]:
    files: set[str] = set()
    for current, folders, names in os.walk(folder, followlinks=False):
        current_path = Path(current)
        folders[:] = [
            name
            for name in folders
            if not is_excluded_folder((current_path / name).relative_to(claude_dir).as_posix())
        ]
        for name in names:
            candidate = current_path / name
            if candidate.is_file():
                files.add(candidate.relative_to(claude_dir).as_posix())
    return files
