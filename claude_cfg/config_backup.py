"""A copy of the config file, kept before a switch drops settings from it.

A folder switch writes a new config, and the old one may hold the only copy
of something the new one no longer has: the settings of a backend set up
with ``claude-cfg init`` it replaces, or a saved passphrase or a key file
that opens versions it leaves behind. The copy sits next to the config in
the tool's own folder, owner-only like the config. An earlier copy is never
overwritten: a later one gets the time in its name. Every copy is read back
for the keys it holds, newest first (:mod:`claude_cfg.reading_keys`).
"""

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional, Tuple

from claude_cfg.private_file import write_private_bytes

BACKUP_STEM = "config.before-history-folder"
# ``config.before-history-folder.20261130T101500-2.json``: the time, then a counter.
_STAMPED_NAME = re.compile(re.escape(BACKUP_STEM) + r"\.(\d{8}T\d{6})(?:-(\d+))?\.json")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ConfigFileBackup:
    """Saves a copy of ``config_path`` under a name that says what it is."""

    def __init__(self, config_path: Path, clock: Callable[[], datetime] = _utc_now) -> None:
        self._config_path = config_path
        self._clock = clock

    def save_copy(self) -> Optional[Path]:
        """The copy's path, or None when there is no config file to copy."""
        if not self._config_path.is_file():
            return None
        target = self._free_path()
        write_private_bytes(target, self._config_path.read_bytes())
        return target

    def all_copies(self) -> Tuple[Path, ...]:
        """Every copy, newest first by the time in its name. A name without
        a time (the first copy, or one renamed) counts as older than every
        stamped one, and those are ordered by their modification time."""
        try:
            candidates = list(self._config_path.parent.glob(f"{BACKUP_STEM}*.json"))
        except OSError:
            return ()
        return tuple(sorted(candidates, key=_age_key, reverse=True))

    def _free_path(self) -> Path:
        first = self._config_path.with_name(f"{BACKUP_STEM}.json")
        if not first.exists():
            return first
        stamp = self._clock().strftime("%Y%m%dT%H%M%S")
        candidate = self._config_path.with_name(f"{BACKUP_STEM}.{stamp}.json")
        counter = 2
        while candidate.exists():
            candidate = self._config_path.with_name(f"{BACKUP_STEM}.{stamp}-{counter}.json")
            counter += 1
        return candidate


def _age_key(path: Path) -> tuple:
    """Sorts older copies first: unstamped ones by modification time, then
    stamped ones by the time and counter in their names."""
    stamped = _STAMPED_NAME.fullmatch(path.name)
    if stamped is not None:
        return (1, stamped.group(1), int(stamped.group(2) or 1), 0)
    try:
        modified = path.stat().st_mtime_ns
    except OSError:
        modified = 0
    return (0, "", 0, modified)
