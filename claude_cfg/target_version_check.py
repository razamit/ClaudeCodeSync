"""Opening an encrypted version that only the target of a switch holds.

The copy checks every version that the current history and the target both
hold. A version only the target holds (one that retention removed from the
current history since, or any version when the copy is skipped) is checked
here: the newest encrypted one is opened before the config is written, so a
switch never drops or hides the key it needs. A placeholder the sync app
has not filled, or a file cut short, is passed over for the next newest.
"""

from dataclasses import dataclass, field
from typing import Collection, Optional

from claude_cfg.damaged_snapshot import is_truncated_envelope
from claude_cfg.encryption import is_encrypted
from claude_cfg.errors import ClaudeCfgError
from claude_cfg.providers.base import StorageProvider
from claude_cfg.snapshot_index import SnapshotIndexManager


def unreadable_after_switch_message(snapshot_id: int) -> str:
    return (
        f"Version {snapshot_id} already in the target is encrypted with another key or a "
        "passphrase, or its file is damaged or not fully downloaded, so this switch would leave "
        "it unreadable. Nothing was switched."
    )


@dataclass(frozen=True)
class EncryptedTargetVersion:
    """One whole encrypted version file from the target."""

    snapshot_id: int
    envelope: bytes = field(repr=False)


class TargetVersionCheck:
    """Finds the newest whole encrypted version in ``target`` not yet checked."""

    def __init__(self, target: StorageProvider) -> None:
        self._target = target

    def newest_unchecked(self, checked_keys: Collection[str]) -> Optional[EncryptedTargetVersion]:
        """The newest encrypted version whose key is not in ``checked_keys``,
        passing over plain, empty, cut-short and unreadable files."""
        for parsed in reversed(SnapshotIndexManager(self._target).list_parsed_keys()):
            if parsed.key in checked_keys:
                continue
            try:
                blob = self._target.download(parsed.key)
            except (ClaudeCfgError, OSError, ValueError):
                continue
            if is_encrypted(blob) and not is_truncated_envelope(blob):
                return EncryptedTargetVersion(parsed.snapshot_id, blob)
        return None
