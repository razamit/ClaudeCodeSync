"""Whether this tool folder was copied here from another computer.

The computer id is a file in the tool's folder, and the config names the
subfolder of a chosen history folder it saves to. When the tool's folder is
copied to another computer (Migration Assistant, a backup restore, a disk
clone, dotfile sync), both computers would save into the same subfolder,
which decision row 23 exists to prevent. So the tool's folder also keeps a
fingerprint of the machine it was set up on, and a save to a chosen folder
is refused when the fingerprint is not this machine's.

- No fingerprint kept yet (an install from before this check, or a new
  one): this machine's is kept. Nothing else changes.
- This machine's identifier cannot be read: no check at all.
- A different fingerprint with the default local folder: no change, and the
  kept fingerprint stays, so the check still works if a folder is chosen later.
- A different fingerprint for a backend set up with ``init``: never read,
  each computer has its own remote setup there.
"""

from typing import Optional

from claude_cfg.computer_id import ComputerIdStore, make_new_computer_id
from claude_cfg.config import is_automatic_default
from claude_cfg.copied_settings_message import copied_settings_text
from claude_cfg.errors import CopiedSettingsError
from claude_cfg.history_folder import history_folder_settings
from claude_cfg.machine_fingerprint import MachineFingerprintStore, fingerprint_of
from claude_cfg.machine_identity import MachineIdentitySource, PlatformMachineIdentity
from claude_cfg.paths import computer_id_file, machine_fingerprint_file


class MachineBindingManager:
    """Compares the kept fingerprint with this machine's, and keeps it."""

    def __init__(
        self,
        identity: MachineIdentitySource,
        fingerprints: MachineFingerprintStore,
        ids: ComputerIdStore,
    ) -> None:
        self._identity = identity
        self._fingerprints = fingerprints
        self._ids = ids
        self._current: Optional[str] = None
        self._read = False

    def current_fingerprint(self) -> Optional[str]:
        """This machine's fingerprint, read once; None when it cannot be read."""
        if not self._read:
            identifier = self._identity.read()
            self._current = fingerprint_of(identifier) if identifier else None
            self._read = True
        return self._current

    def copied_here(self) -> bool:
        """Whether the kept fingerprint belongs to another machine. Writes nothing."""
        kept = self._fingerprints.load()
        if kept is None:
            return False
        current = self.current_fingerprint()
        return current is not None and current != kept

    def settings_copied(self, cfg: dict) -> bool:
        """Whether saving must be refused: copied, and saving to a chosen folder."""
        return history_folder_settings(cfg) is not None and self.copied_here()

    def check_before_save(self, cfg: dict) -> bool:
        """:meth:`settings_copied`, keeping this machine's fingerprint first
        when none is kept yet. A backend set up with ``init`` is never checked,
        and the default folder only until a fingerprint is kept."""
        if not is_automatic_default(cfg):
            return False
        kept = self._fingerprints.load()
        chosen_folder = history_folder_settings(cfg) is not None
        if kept is not None and not chosen_folder:
            return False
        current = self.current_fingerprint()
        if current is None:
            return False
        if kept is None:
            self._fingerprints.save(current)
            return False
        return chosen_folder and current != kept

    def keep_current(self) -> None:
        """Keep this machine's fingerprint, when it can be read."""
        current = self.current_fingerprint()
        if current is not None and current != self._fingerprints.load():
            self._fingerprints.save(current)

    def rebind_if_copied(self) -> None:
        """On a copy, give this computer a new id and keep its fingerprint.
        Call only once the config no longer names the old id's subfolder."""
        if self.copied_here():
            self._ids.save(make_new_computer_id())
        self.keep_current()


class MachineBoundIdStore:
    """The computer id for ``folder use``: on a copy, a new one, kept only by
    :meth:`commit` once the switch succeeded. Until then the old id and the
    old fingerprint stay, so a switch that fails still leaves saving refused."""

    def __init__(self, ids: ComputerIdStore, binding: MachineBindingManager) -> None:
        self._ids = ids
        self._binding = binding
        self._pending_id: Optional[str] = None

    @property
    def path(self):
        return self._ids.path

    def load(self) -> Optional[str]:
        return self._ids.load()

    @property
    def pending_id(self) -> Optional[str]:
        """The new id this switch uses on a copy, not kept yet; else None."""
        return self._pending_id

    def load_or_create(self) -> str:
        if self._binding.copied_here():
            self._pending_id = make_new_computer_id()
            return self._pending_id
        return self._ids.load_or_create()

    def commit(self) -> None:
        if self._pending_id is not None:
            self._ids.save(self._pending_id)
            self._pending_id = None
        self._binding.keep_current()


def build_machine_binding() -> MachineBindingManager:
    """The binding for this machine's tool folder."""
    return MachineBindingManager(
        PlatformMachineIdentity(),
        MachineFingerprintStore(machine_fingerprint_file()),
        ComputerIdStore(computer_id_file()),
    )


def refuse_save_when_copied(cfg: dict, binding: Optional[MachineBindingManager] = None) -> None:
    """Raise :class:`CopiedSettingsError` before a save that would write into
    another computer's history."""
    if (binding or build_machine_binding()).check_before_save(cfg):
        raise CopiedSettingsError(copied_settings_text())
