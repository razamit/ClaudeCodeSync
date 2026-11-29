"""A copy of the config file, kept before a switch replaces a backend.

Replacing a backend set up with ``claude-cfg init`` writes a new config, and
the old one may hold the only copy of that backend's settings, such as a
saved passphrase. The copy sits next to the config in the tool's own folder,
owner-only like the config. An earlier copy is never overwritten: a later
one gets the time in its name.
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from claude_cfg.private_file import write_private_bytes

BACKUP_STEM = "config.before-history-folder"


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
