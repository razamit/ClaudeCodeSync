"""Applying a restore plan: write what changed, then delete what it says to.

Every write and delete is checked again here, not only when the plan is
built, so a plan that was tampered with or built from a hostile snapshot
still cannot touch anything outside the tracked roots.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Mapping, Optional

from claude_cfg.display_text import printable_text
from claude_cfg.errors import RestoreConflictError, UnsafeSnapshotEntryError
from claude_cfg.exclusion_filter import is_excluded
from claude_cfg.external_members import is_external_member
from claude_cfg.file_modes import grant_stored_execute
from claude_cfg.file_references import is_denied_for_reference
from claude_cfg.path_identity import path_identity
from claude_cfg.path_matching import CaseProbe, folder_ignores_case
from claude_cfg.restore_plan import RestorePlan
from claude_cfg.snapshot_names import (
    check_member_name,
    is_member_name_in_normal_form,
    platform_relative_path,
)
from claude_cfg.tracked_files import is_root, is_under_roots


@dataclass
class AppliedRestore:
    written: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    refused_deletes: list[str] = field(default_factory=list)
    # Refused deletes with a reason of their own: a symlink on the way that
    # leads somewhere a restore never deletes, or a file the system kept.
    refused_delete_reasons: dict[str, str] = field(default_factory=dict)
    # Created files whose saved execute bit could not be set.
    not_made_executable: list[str] = field(default_factory=list)


# Why the delete gate refused a name, when it is not about where it leads.
REFUSED_DELETE_REASON = "it is excluded, outside the tracked folders, or behind a symlink"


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
    (:func:`resolve_inside`): when a symlinked folder on the way leads it
    onto a path the exclusion filter excludes, or onto another path the
    deny list names (history, logs, caches), it is refused with a reason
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
        if not is_member_name_in_normal_form(relative_path, self._windows):
            return False
        posix_path = platform_relative_path(relative_path, self._windows)
        if is_excluded(posix_path) or not is_under_roots(posix_path, self._roots):
            return False
        path = self._target_dir / relative_path
        if not path.resolve().is_relative_to(self._base):
            return False
        if self.landing_refusal(relative_path) is not None:
            return False
        return path.is_file() or path.is_symlink()

    def landing_refusal(self, relative_path: str) -> Optional[str]:
        """Why a delete of ``relative_path`` would land in the wrong place, or
        None. The landing is the folder resolved plus the file's own name, so
        a symlink that is itself the file is removed, not what it points to."""
        path = self._target_dir / relative_path
        landing = path.parent.resolve() / path.name
        if not landing.is_relative_to(self._base):
            return None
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
            return self.landing_refusal(relative_path) or REFUSED_DELETE_REASON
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


class RestoreWriter:
    """Writes the files a plan changes and deletes the files it removes."""

    def __init__(self, case_probe: Optional[CaseProbe] = None) -> None:
        self._case_probe = case_probe or folder_ignores_case

    @staticmethod
    def check_destinations(plan: RestorePlan) -> None:
        """Refuse the whole plan if a file and a folder are swapped, or if any
        write would land outside the target."""
        if plan.conflicts:
            raise RestoreConflictError(
                "Nothing was written, because a file and a folder are swapped between "
                "this machine and the snapshot. Move these aside and pull again: "
                + "; ".join(printable_text(conflict) for conflict in plan.conflicts)
            )
        base = plan.target_dir.resolve()
        for relative_path in plan.files_to_write:
            resolve_inside(plan.target_dir, base, relative_path)

    def apply(self, plan: RestorePlan, member_modes: Optional[Mapping[str, int]] = None) -> AppliedRestore:
        """Write and delete what ``plan`` says. ``member_modes`` are the saved
        permission bits per snapshot member; a file this creates gets the
        saved execute bits back, an overwritten file keeps its mode. A file
        whose bits cannot be set is still written and is listed in
        :attr:`AppliedRestore.not_made_executable`."""
        applied = AppliedRestore()
        base = plan.target_dir.resolve()
        self.check_destinations(plan)
        modes = _ModeLookup(member_modes or {}, lambda: self._case_probe(plan.target_dir))
        created = set(plan.to_create)
        for relative_path in plan.files_to_write:
            if is_external_member(relative_path):
                continue
            content = plan.content_to_write[relative_path]
            destination = write_inside(plan.target_dir, base, relative_path, content)
            if relative_path in created and not grant_stored_execute(
                destination, modes.get(relative_path)
            ):
                applied.not_made_executable.append(relative_path)
            applied.written.append(relative_path)
        deleter = SafeDeleter(plan.target_dir, plan.tracked_roots)
        for relative_path in plan.to_delete:
            refusal = deleter.delete_or_explain(relative_path)
            if refusal is None:
                applied.deleted.append(relative_path)
                continue
            applied.refused_deletes.append(relative_path)
            if refusal != REFUSED_DELETE_REASON:
                applied.refused_delete_reasons[relative_path] = refusal
        return applied


class _ModeLookup:
    """Saved permission bits by the path a plan writes. On a disk that
    ignores case the plan may spell an existing folder the way the disk
    does, so an exact member name is tried first and, only on such a disk,
    the folded comparison form second. On a case-sensitive disk a member
    never inherits the bits of a case twin. ``ignores_case`` is asked only
    when an exact name misses, so a plain restore writes no probe file."""

    def __init__(self, member_modes: Mapping[str, int], ignores_case: Callable[[], bool]) -> None:
        self._exact = dict(member_modes)
        self._ignores_case = ignores_case
        self._by_identity: Optional[dict[str, int]] = None

    def get(self, relative_path: str) -> Optional[int]:
        if relative_path in self._exact:
            return self._exact[relative_path]
        if self._by_identity is None:
            self._by_identity = self._folded_modes() if self._ignores_case() else {}
        return self._by_identity.get(path_identity(relative_path))

    def _folded_modes(self) -> dict[str, int]:
        folded: dict[str, int] = {}
        for name in sorted(self._exact):
            folded.setdefault(path_identity(name), self._exact[name])
        return folded


def resolve_inside(target_dir: Path, base: Path, relative_path: str) -> Path:
    """The real destination of a path, refused when it lands outside ``base``
    or on a path the exclusion filter excludes.

    The exclusion check runs on where the write really lands, after symlinks
    are followed, so neither an odd spelling nor a symlinked folder can put
    a file into ``projects/`` or a plugin's private data folder.
    """
    check_member_name(relative_path)
    destination = (target_dir / relative_path).resolve()
    if not destination.is_relative_to(base):
        raise UnsafeSnapshotEntryError(f"Refusing unsafe zip entry: {relative_path!r}")
    if is_excluded(destination.relative_to(base).as_posix()):
        raise UnsafeSnapshotEntryError(
            f"Refusing zip entry that would write an excluded path: {relative_path!r}"
        )
    return destination


def write_inside(target_dir: Path, base: Path, relative_path: str, content: bytes) -> Path:
    """Write one file, refusing any path that resolves outside ``base`` or
    onto an excluded path. Returns where it was written."""
    destination = resolve_inside(target_dir, base, relative_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)
    return destination
