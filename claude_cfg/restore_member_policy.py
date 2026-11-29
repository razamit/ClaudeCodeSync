"""Which snapshot members a restore may write on this machine.

A snapshot's own tracked list holds every file its push added through a
reference, and an earlier build let a reference add files it no longer
would, such as ``history.jsonl`` named in a permission rule. Restoring that
copy would replace the live prompt history with an old one.

So a restore writes a member only when this machine's configured tracked
list (the list in the config, not the one expanded through references)
names it, or when a reference could add a file like it today (see
:func:`claude_cfg.file_references.may_add_by_reference`, judged with the
execute bit the member was saved with). Any other member is left untouched
with :data:`NOT_TRACKED_REASON`, so the preview, ``diff`` and the restore
all say so. Members that live outside the Claude folder (``_external/``)
are not files here and are never held back.
"""

import stat
from typing import Iterable, Optional

from claude_cfg.external_members import is_external_member
from claude_cfg.file_references import may_add_by_reference
from claude_cfg.tracked_files import is_under_roots, safe_roots

NOT_TRACKED_REASON = (
    "left untouched, this machine does not track it, and a file named in a tracked file "
    "is restored only when it is a script or a Markdown file"
)


class RestoreMemberPolicy:
    """Says why a member must not be written, or None when it may be."""

    def __init__(self, configured_roots: Iterable[str]) -> None:
        self._roots = safe_roots(configured_roots)

    def skip_reason(self, member_name: str, stored_bits: Optional[int]) -> Optional[str]:
        if is_external_member(member_name) or is_under_roots(member_name, self._roots):
            return None
        executable = stored_bits is not None and bool(stored_bits & stat.S_IXUSR)
        if may_add_by_reference(member_name, executable):
            return None
        return NOT_TRACKED_REASON
