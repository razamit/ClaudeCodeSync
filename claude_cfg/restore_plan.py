"""Deciding what a restore would change, without writing anything.

A :class:`RestorePlan` sorts every file into one group. Pull, ``pull
--dry-run`` and ``diff`` all build the same plan, so what is shown is exactly
what a pull then does.

Local files are matched to snapshot members by exact name first. Only when
the target folder ignores case (see :mod:`claude_cfg.path_matching`) does a
file spelled with different case on disk count as the same file, never a
local extra, and keep its on-disk spelling when it is overwritten.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from claude_cfg import path_matching
from claude_cfg.content_transform import PathTokenTransform
from claude_cfg.delete_gate import SafeDeleter
from claude_cfg.exclusion_filter import is_excluded
from claude_cfg.path_matching import CaseProbe, PathMatcher
from claude_cfg.restore_member_policy import RestoreMemberPolicy
from claude_cfg.restore_selection import RestoreSelection
from claude_cfg.snapshot_contents import SnapshotContents
from claude_cfg.target_folder import TargetFolderInspector
from claude_cfg.tracked_files import list_tracked_files, safe_roots
from claude_cfg.volatile_values import same_apart_from_volatile_values

# Builds the delete gate for a target folder and its tracked roots, the
# same gate the writer deletes through (claude_cfg.delete_gate).
DeleteGateFactory = Callable[[Path, list[str]], SafeDeleter]

# Decides whether two copies of one file (path, first bytes, second bytes)
# differ only in values Claude Code rewrites by itself.
VolatileValuesCheck = Callable[[str, bytes, bytes], bool]

CASE_DUPLICATE_REASON = (
    "left untouched, the snapshot has another file whose name differs only in case, "
    "and this folder treats them as one name"
)


@dataclass(frozen=True)
class RestorePlan:
    """What restoring one snapshot onto ``target_dir`` would do.

    ``to_create`` and ``to_overwrite`` are written, ``to_delete`` is removed,
    ``unchanged`` and ``only_local`` (when not exact) are left alone.
    ``content_to_write`` holds the native bytes for every file to write.
    ``left_untouched`` maps a snapshot file that is skipped to the reason,
    such as a symlink that points outside the folder, onto an excluded
    path or onto a file the deny list names, or a file no tracked list lets
    through. ``conflicts`` lists
    places where a file and a folder are swapped; a plan with any is refused.
    ``tracked_roots`` are the roots an exact pull may delete inside.
    ``refused_deletes`` maps a local extra the delete gate refuses, for a
    reason known before anything is written, to that reason; such a file
    is never in ``to_delete``, so it is never listed or backed up as a
    delete.
    ``only_paths`` holds the ``--only`` values of a partial restore, which
    plans just the members they cover and lists no local extras; it is empty
    for a full restore.
    """

    target_dir: Path
    tracked_roots: list[str]
    exact: bool
    to_create: list[str] = field(default_factory=list)
    to_overwrite: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    only_local: list[str] = field(default_factory=list)
    to_delete: list[str] = field(default_factory=list)
    left_untouched: dict[str, str] = field(default_factory=dict)
    refused_deletes: dict[str, str] = field(default_factory=dict)
    conflicts: list[str] = field(default_factory=list)
    content_to_write: dict[str, bytes] = field(default_factory=dict, repr=False)
    only_paths: list[str] = field(default_factory=list)

    @property
    def partial(self) -> bool:
        return bool(self.only_paths)

    @property
    def files_to_write(self) -> list[str]:
        return sorted(self.to_create + self.to_overwrite)

    @property
    def has_changes(self) -> bool:
        return bool(self.to_create or self.to_overwrite or self.to_delete)


class RestorePlanner:
    """Compares a snapshot with a folder on disk."""

    def __init__(
        self,
        transform: PathTokenTransform,
        case_probe: Optional[CaseProbe] = None,
        volatile_values_check: Optional[VolatileValuesCheck] = None,
        member_policy: Optional[RestoreMemberPolicy] = None,
        delete_gate: Optional[DeleteGateFactory] = None,
    ) -> None:
        """``member_policy`` holds back members no tracked list lets through
        (see :mod:`claude_cfg.restore_member_policy`); without one every
        member the exclusion filter allows is planned. ``delete_gate``
        builds the gate local extras are checked against before they are
        planned as deletes, :class:`SafeDeleter` unless given."""
        self._transform = transform
        self._case_probe = case_probe or path_matching.folder_ignores_case
        self._volatile_values_check = volatile_values_check or same_apart_from_volatile_values
        self._member_policy = member_policy
        self._delete_gate = delete_gate or SafeDeleter

    def plan(
        self,
        contents: SnapshotContents,
        target_dir: Path,
        tracked_roots: list[str],
        exact: bool,
        selection: Optional[RestoreSelection] = None,
    ) -> RestorePlan:
        """Raises :class:`RestoreSelectionError` when a ``selection`` path
        covers nothing, before anything is written."""
        roots = safe_roots(tracked_roots)
        plan = RestorePlan(target_dir=target_dir, tracked_roots=roots, exact=exact)
        matcher = PathMatcher(ignores_case=self._case_probe(target_dir))
        inspector = TargetFolderInspector(target_dir, matcher)
        members = self._restorable_members(contents, matcher, selection)
        plan.only_paths.extend(selection.paths if selection is not None else [])
        chosen = self._one_member_per_name(members, matcher, inspector)
        for member_name in sorted(members):
            reason = self._skip_reason(member_name, chosen, contents)
            if reason is not None:
                plan.left_untouched[member_name] = reason
                continue
            self._classify_snapshot_file(plan, inspector, member_name, members[member_name])
        if plan.partial:
            return plan
        member_keys = {matcher.key(name) for name in members}
        plan.only_local.extend(self._only_local(member_keys, matcher, target_dir, roots))
        self._plan_deletes(plan)
        return plan

    def _plan_deletes(self, plan: RestorePlan) -> None:
        """Ask the delete gate about every local extra. One it refuses goes to
        ``refused_deletes`` with the reason; with ``exact`` the rest are
        deletes. The gate is built from the same folder and roots the writer
        builds it from, so the plan and the restore agree."""
        gate = self._delete_gate(plan.target_dir, plan.tracked_roots)
        for relative_path in plan.only_local:
            refusal = gate.refusal_before_applying(relative_path)
            if refusal is not None:
                plan.refused_deletes[relative_path] = refusal
        if plan.exact:
            plan.to_delete.extend(p for p in plan.only_local if p not in plan.refused_deletes)

    def _skip_reason(
        self, member_name: str, chosen: set[str], contents: SnapshotContents
    ) -> Optional[str]:
        """Why a member is left untouched before its file is looked at, or None."""
        if member_name not in chosen:
            return CASE_DUPLICATE_REASON
        if self._member_policy is None:
            return None
        return self._member_policy.skip_reason(member_name, contents)

    @staticmethod
    def _restorable_members(
        contents: SnapshotContents, matcher: PathMatcher, selection: Optional[RestoreSelection]
    ) -> dict[str, bytes]:
        """The snapshot's members that pass the exclusion filter, narrowed to
        the ``--only`` paths when there are any."""
        members = {
            name: stored
            for name, stored in contents.stored_files.items()
            if not is_excluded(name)
        }
        if selection is None:
            return members
        return {name: members[name] for name in selection.pick(members, matcher)}

    @staticmethod
    def _one_member_per_name(
        members: dict[str, bytes], matcher: PathMatcher, inspector: TargetFolderInspector
    ) -> set[str]:
        """The members to restore when several map to one name on this disk.

        On a case-sensitive disk every member has its own name. Otherwise the
        member spelled exactly like the file on disk wins, then the first in
        sorted order.
        """
        groups: dict[str, list[str]] = {}
        for name in sorted(members):
            groups.setdefault(matcher.key(name), []).append(name)
        chosen: set[str] = set()
        for names in groups.values():
            exact = [name for name in names if inspector.exists_exactly(name)]
            chosen.add((exact or names)[0])
        return chosen

    def _classify_snapshot_file(
        self, plan: RestorePlan, inspector: TargetFolderInspector, member_name: str, stored: bytes
    ) -> None:
        relative_path = inspector.on_disk_spelling(member_name)
        symlink_target = inspector.outside_symlink(relative_path)
        if symlink_target is not None:
            plan.left_untouched[relative_path] = f"left untouched, it is a symlink to {symlink_target}"
            return
        excluded_landing = inspector.excluded_destination(relative_path)
        if excluded_landing is not None:
            plan.left_untouched[relative_path] = (
                f"left untouched, it leads to {excluded_landing}, which is never saved or restored"
            )
            return
        denied_landing = inspector.denied_destination(relative_path)
        if denied_landing is not None:
            plan.left_untouched[relative_path] = (
                f"left untouched, it leads to {denied_landing}, which a restore writes "
                "only under its own name"
            )
            return
        conflict = inspector.shape_conflict(relative_path)
        if conflict is not None:
            plan.conflicts.append(conflict)
            return
        native = self._transform.to_local(member_name, stored)
        local_path = plan.target_dir / relative_path
        if not local_path.is_file():
            plan.to_create.append(relative_path)
            plan.content_to_write[relative_path] = native
            return
        if self._same_content(member_name, local_path.read_bytes(), native, stored):
            plan.unchanged.append(relative_path)
            return
        plan.to_overwrite.append(relative_path)
        plan.content_to_write[relative_path] = native

    def _same_content(
        self, relative_path: str, local_content: bytes, native: bytes, stored: bytes
    ) -> bool:
        """Equal as written on this machine, or equal once both are tokenized.

        The second check covers a file that only differs by home path or by
        JSON formatting the tokenizer normalizes. Each pair also counts as
        equal when it differs only in values Claude Code rewrites by itself,
        such as a marketplace's ``lastUpdated`` (see
        :mod:`claude_cfg.volatile_values`).
        """
        if local_content == native:
            return True
        tokenized_local = self._transform.to_stored(relative_path, local_content)
        if tokenized_local == stored:
            return True
        return self._volatile_values_check(
            relative_path, local_content, native
        ) or self._volatile_values_check(relative_path, tokenized_local, stored)

    @staticmethod
    def _only_local(
        member_keys: set[str], matcher: PathMatcher, target_dir: Path, roots: list[str]
    ) -> list[str]:
        """Tracked local files the snapshot does not have, never one behind a
        symlink that leaves the folder."""
        base = target_dir.resolve()
        return [
            relative_path
            for relative_path in list_tracked_files(roots, target_dir)
            if matcher.key(relative_path) not in member_keys
            and (target_dir / relative_path).resolve().is_relative_to(base)
        ]
