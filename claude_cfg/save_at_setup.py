"""The save made as soon as the user sets the tool up.

The user's yes at setup is the moment saving starts. Without a save then, a
change made later in the same session would land in the next version, and
the settings as they were at setup would never be saved. A setup from
nothing drops the old sync state, so right after ``folder use`` or ``folder
use-default`` sets up a computer that had no config, :class:`SaveAtSetup`
saves every file through the same auto-save the session hook runs: the same
tracked files, encryption, label and retention (decision row 37 point 4).
Into an empty history that is the first version; into one that already
holds versions it is a full copy.

It runs after the switch has released the auto-save lock and after the
switch report is printed, so an interrupted save still leaves the user with
where the earlier versions went and where a new key file is (decision row
38 point 3). A save that fails never raises: the setup stays in place, and
the next session start saves instead. An interrupt is not a failure and is
passed on, as an interrupt anywhere else is. When the save saved nothing
but the history holds more versions afterwards than before it (a session
hook saved one meanwhile), nothing is said about this save, since a line
about it would be untrue.
"""

from typing import Callable, Optional

from claude_cfg.autosave_manager import AutoSaveOutcome, AutoSaveResult, error_reason
from claude_cfg.folder_switch_result import FolderSwitchResult


class SaveAtSetup:
    """``load_config`` reads the config the setup wrote, ``run_autosave``
    runs the session hook's auto-save for it, and ``count_versions`` counts
    the versions in its history."""

    def __init__(
        self,
        load_config: Callable[[], dict],
        run_autosave: Callable[[dict], AutoSaveResult],
        count_versions: Callable[[dict], int],
    ) -> None:
        self._load_config = load_config
        self._run_autosave = run_autosave
        self._count_versions = count_versions

    def save_after(self, result: FolderSwitchResult) -> Optional[AutoSaveResult]:
        """What the save after the switch ``result`` did. None when the
        switch changed nothing, so no save was tried, or when nothing true
        can be said about it."""
        if result.unchanged:
            return None
        try:
            cfg = self._load_config()
            before = self._count_versions(cfg)
            saved = self._run_autosave(cfg)
        except Exception as error:  # noqa: BLE001 - the setup stays; the hook saves later
            return AutoSaveResult(AutoSaveOutcome.FAILED, reason=error_reason(error))
        if saved.outcome is not AutoSaveOutcome.SAVED and self._saved_meanwhile(cfg, before):
            return None
        return saved

    def _saved_meanwhile(self, cfg: dict, before: int) -> bool:
        """Whether the history holds more versions than before a save that
        did not save one, such as when a session hook saved one between the
        count and this save."""
        try:
            return self._count_versions(cfg) > before
        except Exception:  # noqa: BLE001
            return False
