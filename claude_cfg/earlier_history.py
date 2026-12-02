"""The versions an earlier setup left in the tool's own history folder.

Deleting ``config.json`` is the only way to start over, so before setup the
tool's own history folder can still hold versions. A setup from nothing is a
fresh start and never reads, copies or adopts them (decision row 37). They
are only counted, by their file names, so ``folder show`` and the setup can
say how many there are and where. No file is opened.

A history folder, or its versions folder, that cannot be listed counts as
holding versions whose number is not known (decision row 38 point 2): it is
moved aside like the rest, since a rename needs no read access to it.
"""

import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from claude_cfg.providers.read_only_local import ReadOnlyLocalProvider
from claude_cfg.snapshot_index import SnapshotIndexManager
from claude_cfg.snapshot_keys import SNAPSHOT_PREFIX

_VERSIONS_FOLDER = SNAPSHOT_PREFIX.rstrip("/")


@dataclass(frozen=True)
class EarlierVersions:
    """Where the earlier versions are and how many there are. ``count`` is
    None when the folder could not be listed, so their number is not known."""

    path: Path
    count: Optional[int]


def count_local_versions(folder: Path) -> int:
    """How many versions the local history ``folder`` holds, by file name
    alone. 0 when it does not exist. Only reads the list of names."""
    if not folder.is_dir():
        return 0
    return len(SnapshotIndexManager(ReadOnlyLocalProvider(folder)).list_parsed_keys())


def _refuse(error: OSError) -> None:
    raise error


def _require_listable(folder: Path) -> None:
    """Raise OSError when ``folder`` or anything in its versions folder
    cannot be listed. Listing a folder whose entries cannot be read is
    otherwise silent, and would count as holding no versions."""
    if _VERSIONS_FOLDER not in os.listdir(folder):
        return
    for _ in os.walk(folder / _VERSIONS_FOLDER, onerror=_refuse):
        pass


def find_earlier_versions(folder: Path) -> Optional[EarlierVersions]:
    """The versions in ``folder``, or None when it holds none. A folder that
    is there but cannot be listed gives a count of None."""
    try:
        if not stat.S_ISDIR(os.stat(folder).st_mode):
            return None
        _require_listable(folder)
        count = count_local_versions(folder)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError:
        return EarlierVersions(folder, None)
    return EarlierVersions(folder, count) if count else None
