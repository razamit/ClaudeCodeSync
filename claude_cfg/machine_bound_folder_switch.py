"""``folder use`` and ``folder use-default`` with the machine fingerprint kept.

On a computer whose tool folder was copied from another one, ``folder use``
gives this computer a new id, so it carries on as a first-time ``folder use``
into a new subfolder: the existing copy step reads the versions of the
history it was pointing at and writes only the new subfolder. The other
computer's subfolder is never written, renamed or pruned. The new id and
this machine's fingerprint are kept only after the switch succeeded.
``folder use-default`` switches as usual, then does the same.
"""

from typing import Callable, Optional

from claude_cfg.computer_id import ComputerIdStore
from claude_cfg.history_folder_manager import FolderSwitchResult, HistoryFolderManager
from claude_cfg.history_key_setup import FolderEncryptionChoice
from claude_cfg.machine_binding import MachineBindingManager, MachineBoundIdStore, build_machine_binding
from claude_cfg.paths import computer_id_file

# Builds the folder manager with the given computer id store.
FolderManagerFactory = Callable[[ComputerIdStore], HistoryFolderManager]


class MachineBoundFolderSwitch:
    def __init__(
        self,
        manager_factory: FolderManagerFactory,
        binding: Optional[MachineBindingManager] = None,
        ids: Optional[ComputerIdStore] = None,
    ) -> None:
        self._manager_factory = manager_factory
        self._binding = binding or build_machine_binding()
        self._ids = ids or ComputerIdStore(computer_id_file())

    def use_folder(
        self, raw_folder: str, choice: FolderEncryptionChoice, replace_backend: bool = False
    ) -> FolderSwitchResult:
        bound_ids = MachineBoundIdStore(self._ids, self._binding)
        result = self._manager_factory(bound_ids).use_folder(raw_folder, choice, replace_backend)
        bound_ids.commit()
        return result

    def use_default(
        self, choice: FolderEncryptionChoice, replace_backend: bool = False, copy_versions: bool = True
    ) -> FolderSwitchResult:
        manager = self._manager_factory(self._ids)
        result = manager.use_default(choice, replace_backend, copy_versions=copy_versions)
        self._binding.rebind_if_copied()
        return result
