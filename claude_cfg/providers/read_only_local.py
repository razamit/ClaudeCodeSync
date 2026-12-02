"""A local history that is only ever read: another computer's subfolder, or
a history found at the top of a chosen folder.

Scanning a folder and restoring from another history must never write into
it, so this provider refuses every write and never creates a folder.
"""

from pathlib import Path

from claude_cfg.errors import HistoryFolderError
from claude_cfg.providers.local import LocalProvider


class ReadOnlyLocalProvider(LocalProvider):
    """A :class:`LocalProvider` over ``root`` that refuses uploads and deletes."""

    def __init__(self, root: Path) -> None:
        super().__init__({"local": {"path": str(root), "create_missing": False}})

    def upload(self, key: str, content: bytes) -> None:
        raise HistoryFolderError(f"{self.root} is read here and is never written to.")

    def delete(self, key: str) -> None:
        raise HistoryFolderError(f"{self.root} is read here and is never written to.")
