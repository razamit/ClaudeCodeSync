"""The gate every delete a restore or an undo makes goes through.

The restore planner asks the same gate before it lists a delete
(:meth:`SafeDeleter.refusal_before_applying`), and the writer asks it again
when it deletes, so a delete the gate refuses is never shown under Delete
and never recorded in a backup as done.
"""

import os
from pathlib import Path
from typing import Optional

from claude_cfg.exclusion_filter import is_excluded
from claude_cfg.file_references import is_denied_for_reference
from claude_cfg.path_identity import path_identity
from claude_cfg.snapshot_names import is_member_name_in_normal_form, platform_relative_path
from claude_cfg.tracked_files import is_root, is_under_roots

# Why the delete gate refused a name, when it is not about where it leads.
REFUSED_DELETE_REASON = "it is excluded, outside the tracked folders, or behind a symlink"
LEADS_OUTSIDE_REASON = "it leads outside the Claude folder"


class SafeDeleter:
    """Deletes files under ``target_dir`` only when every safety rule allows it.

    A name must be in the normal form restore itself accepts
    (:func:`claude_cfg.snapshot_names.check_member_name`, split the way this
    system splits names, or as ``windows`` says): never absolute, never with
    ``..``, an empty or a ``.`` part. So a file restore wrote, such as
    ``commands/note\\`` on macOS, can be removed again, and nothing else can.
    The tracked roots are split the same way, so a root and a name always
    compare as the same path.

    Where the delete really lands is checked as well, the way a write is
    (:func:`claude_cfg.restore_writer.resolve_inside`): when a symlinked
    folder on the way leads it outside the Claude folder, onto a path the
    exclusion filter excludes, or onto another path the deny list names
    (history, logs, caches), it is refused with a reason
    (:meth:`landing_refusal`). A file the system will not remove (a
    read-only folder, a file in use) is refused too, never raised.
    """

    def __init__(
        self, target_dir: Path, tracked_roots: list[str], windows: Optional[bool] = None
    ) -> None:
        self._target_dir = target_dir
        self._base = target_dir.resolve()
        self._roots = [platform_relative_path(root, windows) for root in tracked_roots]
        self._windows = windows

    def may_delete(self, relative_path: str) -> bool:
        if self.refusal_before_applying(relative_path) is not None:
            return False
        path = self._target_dir / relative_path
        return path.is_file() or path.is_symlink()

    def refusal_before_applying(self, relative_path: str) -> Optional[str]:
        """Why the gate refuses to delete ``relative_path`` whatever the file
        holds, or None. A refusal for the name or the place it is in gives
        :data:`REFUSED_DELETE_REASON`; one for where it leads names that."""
        if not is_member_name_in_normal_form(relative_path, self._windows):
            return REFUSED_DELETE_REASON
        posix_path = platform_relative_path(relative_path, self._windows)
        if is_excluded(posix_path) or not is_under_roots(posix_path, self._roots):
            return REFUSED_DELETE_REASON
        if not (self._target_dir / relative_path).resolve().is_relative_to(self._base):
            return REFUSED_DELETE_REASON
        return self.landing_refusal(relative_path)

    def landing_refusal(self, relative_path: str) -> Optional[str]:
        """Why a delete of ``relative_path`` would land in the wrong place, or
        None. The landing is the folder resolved plus the file's own name, so
        a symlink that is itself the file is removed, not what it points to.
        A Claude folder that is itself a symlink is resolved the same way, so
        it is no reason to refuse."""
        path = self._target_dir / relative_path
        landing = path.parent.resolve() / path.name
        if not landing.is_relative_to(self._base):
            return LEADS_OUTSIDE_REASON
        landing_path = landing.relative_to(self._base).as_posix()
        if is_excluded(landing_path):
            return f"it leads to {landing_path}, which is never saved or restored"
        own_path = platform_relative_path(relative_path, self._windows)
        if path_identity(landing_path) == path_identity(own_path):
            return None
        if is_denied_for_reference(landing_path, windows=False):
            return f"it leads to {landing_path}, which is never deleted through a symlink"
        return None

    def delete_or_explain(self, relative_path: str) -> Optional[str]:
        """Remove one file and any folders it leaves empty. None when it was
        removed, otherwise why not: :data:`REFUSED_DELETE_REASON` for a name
        the gate refuses, or a reason that names the file's own problem."""
        if not self.may_delete(relative_path):
            return self.refusal_before_applying(relative_path) or REFUSED_DELETE_REASON
        try:
            (self._target_dir / relative_path).unlink()
        except OSError as error:
            return f"it could not be removed ({error.strerror or error})"
        self.remove_empty_folders(relative_path)
        return None

    def delete(self, relative_path: str) -> bool:
        """Remove one file and any folders it leaves empty. False when refused
        or when the system would not remove it."""
        return self.delete_or_explain(relative_path) is None

    def remove_empty_folders(self, relative_path: str) -> None:
        """Remove emptied parent folders inside a tracked root, never the root.
        A folder the system will not list or remove is left where it is."""
        parent = relative_path.rsplit("/", 1)[0] if "/" in relative_path else ""
        while parent and not is_root(parent, self._roots) and is_under_roots(parent, self._roots):
            folder = self._target_dir / parent
            try:
                if folder.is_symlink() or not folder.is_dir() or any(folder.iterdir()):
                    return
                os.rmdir(folder)
            except OSError:
                return
            parent = parent.rsplit("/", 1)[0] if "/" in parent else ""
