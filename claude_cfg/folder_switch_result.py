"""What a folder switch did, for the report ``folder use`` and ``folder use-default`` print."""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from claude_cfg.earlier_history import EarlierVersions
from claude_cfg.history_copy import CopyReport


@dataclass(frozen=True)
class FreshStart:
    """What a setup from nothing left as it was (decision rows 37 and 38)."""

    # The versions already in the history now in use, kept as they are.
    kept_versions: int = 0
    # Where the versions an earlier setup left in the tool's own history
    # folder were moved aside to (decision row 38 point 1).
    earlier: Optional[EarlierVersions] = None


@dataclass(frozen=True)
class FolderSwitchResult:
    """What a switch did. ``unchanged`` means it was already set up this way."""

    history_path: Path
    unchanged: bool
    encrypted: bool
    autosave_on: bool
    previous_history_path: Optional[Path] = None
    copy: Optional[CopyReport] = None
    key_file: Optional[Path] = None
    key_created: bool = False
    key_copied_from: Optional[Path] = None
    replaced_backend: Optional[str] = None
    # The history whose versions were left behind because of --no-copy.
    not_copied_from: Optional[Path] = None
    # The copy of the old config kept when the switch dropped settings from it.
    config_backup: Optional[Path] = None
    # The versions left encrypted in the target open only with CLAUDE_CFG_PASSPHRASE.
    needs_passphrase_variable: bool = False
    # Set for a setup from nothing (decision row 37).
    fresh_start: Optional[FreshStart] = None
