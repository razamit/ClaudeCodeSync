"""Which snapshot members a restore may write on this machine.

A snapshot's own tracked list holds every file its push added through a
reference, and an earlier build let a reference add files it no longer
would, such as ``history.jsonl`` named in a permission rule. Restoring that
copy would replace the live prompt history with an old one. A restore that
held back everything this machine's list does not name would go too far the
other way: setting up a new computer from another one's history would leave
out the folders that computer chose to track.

So a restore writes a member when any of these holds:

* this machine's configured tracked list (the list in the config, not the
  one expanded through references) covers it;
* it is under one of the default tracked entries;
* it is inside a folder the snapshot's own tracked list names (a reference
  only ever adds single files, so a member inside a tracked folder is never
  a reference capture);
* a reference could add a file like it today (see
  :func:`claude_cfg.file_references.may_add_by_reference`): a script, judged
  by its extension or a ``#!`` at the start of the stored bytes, a Markdown
  file, or a file in a tooling folder.

The deny list (:func:`claude_cfg.file_references.is_denied_for_reference`)
wins over the last three; the exclusion filter wins over all of them. Only
safe folder roots of the snapshot's list count: an empty, ``.``, absolute
or climbing root, or one inside a folder the deny list names, grants
nothing. Any other member is left untouched with a reason, so the preview,
``diff`` and the restore all say so. Members that live outside the Claude
folder (``_external/``) are not files here and are never held back.
"""

from typing import Iterable, Optional

from claude_cfg.config import DEFAULT_TRACKED
from claude_cfg.external_members import is_external_member
from claude_cfg.file_references import REFERENCE_RULES, is_denied_for_reference, may_add_by_reference
from claude_cfg.path_identity import path_identity
from claude_cfg.snapshot_contents import SnapshotContents
from claude_cfg.snapshot_names import platform_relative_path
from claude_cfg.tracked_files import is_root, is_strictly_inside, is_under_roots, safe_roots

# For a member that looks like a file a reference added to the snapshot.
NOT_TRACKED_REASON = (
    "left untouched, this machine does not track it, and a file named in a tracked file "
    "is restored only when it is a script or a Markdown file"
)
# For any other member no tracked list lets through.
NOT_LISTED_REASON = "left untouched, this computer's tracked list does not include it"


def granting_folder_roots(snapshot_tracked: Optional[Iterable[str]]) -> list[str]:
    """The roots of a snapshot's tracked list whose inside a restore may
    write: safe roots (see :func:`claude_cfg.tracked_files.safe_roots`) that
    are not inside a folder the deny list names."""
    denied_folders = REFERENCE_RULES.denied_top_folders
    return [
        root
        for root in safe_roots(snapshot_tracked or [])
        if path_identity(root).split("/")[0] not in denied_folders
    ]


class RestoreMemberPolicy:
    """Says why a member must not be written, or None when it may be."""

    def __init__(self, configured_roots: Iterable[str]) -> None:
        self._roots = safe_roots(configured_roots)
        self._default_roots = safe_roots(DEFAULT_TRACKED)

    def skip_reason(
        self, member_name: str, contents: SnapshotContents, windows: Optional[bool] = None
    ) -> Optional[str]:
        """Why ``member_name`` of ``contents`` is held back, or None. The name
        is split the way the platform will split it (``windows``, as in
        :func:`claude_cfg.snapshot_names.member_name_parts`)."""
        if is_external_member(member_name):
            return None
        relative_path = platform_relative_path(member_name, windows)
        if is_under_roots(relative_path, self._roots):
            return None
        if not is_denied_for_reference(relative_path, windows) and self._listed_elsewhere(
            relative_path, contents
        ):
            return None
        first_bytes = contents.stored_files.get(member_name, b"")
        if may_add_by_reference(relative_path, first_bytes, windows):
            return None
        return self._held_back_reason(relative_path, contents.tracked)

    def _listed_elsewhere(self, relative_path: str, contents: SnapshotContents) -> bool:
        """Under a default entry, or inside a folder the snapshot tracks."""
        return is_under_roots(relative_path, self._default_roots) or is_strictly_inside(
            relative_path, granting_folder_roots(contents.tracked)
        )

    @staticmethod
    def _held_back_reason(relative_path: str, snapshot_tracked: Optional[list[str]]) -> str:
        """The reference reason for a file the snapshot lists as a root of its
        own outside any folder it tracks, which is how a reference capture
        is recorded; the plain reason for anything else."""
        roots = safe_roots(snapshot_tracked or [])
        if is_root(relative_path, roots) and not is_strictly_inside(relative_path, roots):
            return NOT_TRACKED_REASON
        return NOT_LISTED_REASON
