"""Keeping a file's executable bit across a save and a restore.

Save stores each file's permission bits in its zip entry, the standard Unix
way (the high 16 bits of ``external_attr``). Restore reads them back and,
only for a file it creates, adds the execute bits the saved file had, so a
hook script that was deleted and restored still runs.

The rules are deliberately narrow:

* Only execute bits are ever added, and only for a class (owner, group,
  other) that can already read the new file. Nothing becomes writable, and
  nothing becomes more open than the umask-created file plus the saved
  execute bits.
* A file restore overwrites keeps the mode it has on disk.
* The hashes that decide whether anything changed cover the bytes only, so
  storing a mode never makes a snapshot look different.
* Snapshots from older versions stored 0o600 for every entry, which has no
  execute bit, so they restore exactly as before. Entries not marked as
  made on Unix are ignored.
* On Windows nothing is stored and nothing is changed.
"""

import os
import stat
import time
import zipfile
from pathlib import Path
from typing import Optional

UNIX_CREATE_SYSTEM = 3
_MODE_SHIFT = 16
_EXECUTE_BITS = stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
_READ_BITS = stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH
# A read bit sits two places above the execute bit of the same class.
_READ_TO_EXECUTE_SHIFT = 2


def modes_supported() -> bool:
    return os.name != "nt"


def zip_entry_for(member_name: str, local_path: Path) -> zipfile.ZipInfo:
    """A deflated zip entry for ``member_name`` that carries the permission
    bits of ``local_path``. On Windows it carries the 0o600 that a plain
    ``writestr`` would store."""
    entry = zipfile.ZipInfo(member_name, date_time=time.localtime(time.time())[:6])
    entry.compress_type = zipfile.ZIP_DEFLATED
    bits = stat.S_IMODE(local_path.stat().st_mode) if modes_supported() else 0o600
    entry.external_attr = (stat.S_IFREG | bits) << _MODE_SHIFT
    return entry


def stored_permission_bits(entry: zipfile.ZipInfo) -> Optional[int]:
    """The permission bits a zip entry was saved with, or None when it holds
    none (an entry not made on Unix, or with no mode at all)."""
    if entry.create_system != UNIX_CREATE_SYSTEM:
        return None
    bits = stat.S_IMODE(entry.external_attr >> _MODE_SHIFT)
    return bits or None


def execute_bits_to_add(current_bits: int, stored_bits: int) -> int:
    """The execute bits to add to a new file: none unless the saved file was
    executable by its owner, then the saved execute bits limited to the
    classes that can read the new file."""
    if not stored_bits & stat.S_IXUSR:
        return 0
    readable_as_execute = (current_bits & _READ_BITS) >> _READ_TO_EXECUTE_SHIFT
    return stored_bits & _EXECUTE_BITS & readable_as_execute


def grant_stored_execute(path: Path, stored_bits: Optional[int]) -> bool:
    """Add the saved execute bits to a file restore has just created.

    Returns False when the bits were due but could not be set (the file
    system refused the mode change, say). That never stops a restore: the
    file is written either way, and the caller reports it.
    """
    if stored_bits is None or not modes_supported():
        return True
    try:
        current = stat.S_IMODE(path.stat().st_mode)
        extra = execute_bits_to_add(current, stored_bits)
        if extra:
            os.chmod(path, current | extra)
    except OSError:
        return False
    return True
