"""How a snapshot member name splits into folders on this system.

``/`` separates everywhere. ``\\`` separates only on Windows; on macOS and
Linux it is an ordinary character a file name may hold (a file named
``note\\`` is legal there), so save and restore agree on it. Every check that
decides where a member lands, or whether a path may be written or deleted,
splits names through here, so they all see the name the same way.
"""

import os
import re
from typing import Optional

from claude_cfg.errors import UnsafeSnapshotEntryError


def member_name_parts(name: str, windows: Optional[bool] = None) -> list[str]:
    """``name`` split into the folder and file names this system would use.
    ``windows`` defaults to whether this system is Windows."""
    windows = os.name == "nt" if windows is None else windows
    return re.split(r"[/\\]", name) if windows else name.split("/")


def platform_relative_path(name: str, windows: Optional[bool] = None) -> str:
    """``name`` with ``/`` between the parts this system would split it into,
    so a posix-only check sees ``debug\\x.md`` as inside ``debug/`` on Windows."""
    return "/".join(member_name_parts(name, windows))


def check_member_name(name: str, windows: Optional[bool] = None) -> None:
    """Refuse zip entries that are absolute, climb out with ``..``, or are not
    already in normal form.

    A name with an empty, ``.`` or ``..`` component (``./projects/x``,
    ``skills//synced/x``) would be written to a different path than the
    exclusion filter checked, so it is refused. Components are split the
    way this system splits them (:func:`member_name_parts`), so a name a
    save here wrote always opens here; where the write really lands is
    checked again when it is written (:func:`claude_cfg.restore_writer.resolve_inside`).
    :func:`claude_cfg.tracked_files.normalize_root` is not used here: it
    also strips surrounding spaces, and a file name may legitimately end in one.
    """
    parts = member_name_parts(name, windows)
    if parts[0] == "" or ".." in parts:
        raise UnsafeSnapshotEntryError(f"Refusing unsafe zip entry: {name!r}")
    if len(name) > 1 and name[1] == ":":
        raise UnsafeSnapshotEntryError(f"Refusing unsafe zip entry: {name!r}")
    if any(part in ("", ".") for part in parts):
        raise UnsafeSnapshotEntryError(f"Refusing zip entry not in normal form: {name!r}")


def is_member_name_in_normal_form(name: str, windows: Optional[bool] = None) -> bool:
    """True when :func:`check_member_name` accepts ``name``."""
    try:
        check_member_name(name, windows)
    except UnsafeSnapshotEntryError:
        return False
    return True
