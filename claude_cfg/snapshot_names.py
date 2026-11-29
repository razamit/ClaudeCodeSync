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

# Names Windows reserves for devices, as Microsoft's "Naming Files, Paths,
# and Namespaces" page lists them, including the superscript digits it
# counts as COM and LPT numbers. A name followed by an extension is the
# same device (``NUL.txt``).
_DEVICE_DIGITS = "123456789¹²³"
WINDOWS_DEVICE_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{digit}" for digit in _DEVICE_DIGITS}
    | {f"LPT{digit}" for digit in _DEVICE_DIGITS}
)
# Characters the same page reserves in a name, besides the separators and
# ``:``, which are handled on their own: ``< > " | ? *`` and every code
# from 0 through 31.
WINDOWS_RESERVED_CHARACTERS = frozenset('<>"|?*') | frozenset(chr(code) for code in range(32))


def running_on_windows() -> bool:
    """Whether names are split and judged the Windows way when a caller
    does not say. Tests replace it to run the Windows rules on any system."""
    return os.name == "nt"


def member_name_parts(name: str, windows: Optional[bool] = None) -> list[str]:
    """``name`` split into the folder and file names this system would use.
    ``windows`` defaults to whether this system is Windows."""
    windows = running_on_windows() if windows is None else windows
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

    Split the Windows way, a name with a ``:`` anywhere is refused too, since
    NTFS reads ``x.md:stream`` or ``x.md::$DATA`` as a hidden stream of
    ``x.md`` and no file name there can hold one; so is a name with a
    character Windows reserves (:data:`WINDOWS_RESERVED_CHARACTERS`) or a
    part Windows reads as a device (:func:`is_windows_device_name`). Save
    leaves such a file out on Windows (:func:`windows_cannot_hold`), so a
    version saved there never holds a name it cannot open.
    """
    windows = running_on_windows() if windows is None else windows
    parts = member_name_parts(name, windows)
    if parts[0] == "" or ".." in parts:
        raise UnsafeSnapshotEntryError(f"Refusing unsafe zip entry: {name!r}")
    if len(name) > 1 and name[1] == ":":
        raise UnsafeSnapshotEntryError(f"Refusing unsafe zip entry: {name!r}")
    if any(part in ("", ".") for part in parts):
        raise UnsafeSnapshotEntryError(f"Refusing zip entry not in normal form: {name!r}")
    if windows and windows_cannot_hold(name):
        raise UnsafeSnapshotEntryError(f"Refusing zip entry Windows cannot hold: {name!r}")


def windows_cannot_hold(name: str) -> bool:
    """True when a name split the Windows way has a ``:``, a reserved
    character or a part Windows reads as a device."""
    if ":" in name or any(character in WINDOWS_RESERVED_CHARACTERS for character in name):
        return True
    return any(is_windows_device_name(part) for part in member_name_parts(name, windows=True))


def is_windows_device_name(part: str) -> bool:
    """True for a name Windows reads as a device, with or without an
    extension: ``NUL``, ``con.txt``, ``Com1.tar.gz``, ``LPT³`` (see
    :data:`WINDOWS_DEVICE_NAMES`). Spaces before the first dot do not count,
    so ``NUL .txt`` is a device name too."""
    return part.split(".", 1)[0].rstrip(" ").upper() in WINDOWS_DEVICE_NAMES


def is_member_name_in_normal_form(name: str, windows: Optional[bool] = None) -> bool:
    """True when :func:`check_member_name` accepts ``name``."""
    try:
        check_member_name(name, windows)
    except UnsafeSnapshotEntryError:
        return False
    return True
