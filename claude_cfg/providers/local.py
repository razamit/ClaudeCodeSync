from pathlib import Path

from claude_cfg.errors import HistoryFolderUnavailableError
from claude_cfg.private_file import make_private_dirs, write_private_bytes
from claude_cfg.providers.base import StorageProvider


def unavailable_folder_message(folder: Path) -> str:
    return (
        f"The history folder {folder} is not available right now. If it is in a synced "
        "folder, check that the sync app is running and signed in, or that the disk is "
        "connected. Nothing was saved or changed."
    )


class LocalProvider(StorageProvider):
    """Snapshots in a folder on this machine.

    Snapshots hold copies of settings.json and similar files, so every folder
    this provider creates is owner-only (0700) and every object it writes is
    owner-only (0600). A folder the user created beforehand keeps its mode.

    With ``local.create_missing`` set to false (a computer's subfolder in a
    chosen history folder), the folder is never created: when it is missing,
    such as a sync app that is not running, every call raises
    :class:`HistoryFolderUnavailableError` and nothing is written.
    """

    def __init__(self, cfg: dict) -> None:
        section = cfg["local"]
        self._root = Path(section["path"]).expanduser()
        self._create_missing = section.get("create_missing", True) is not False
        if self._create_missing:
            make_private_dirs(self._root)

    @property
    def root(self) -> Path:
        return self._root

    def _require_root(self) -> None:
        if not self._create_missing and not self._root.is_dir():
            raise HistoryFolderUnavailableError(unavailable_folder_message(self._root))

    def upload(self, key: str, content: bytes) -> None:
        self._require_root()
        write_private_bytes(self._root / key, content)

    def download(self, key: str) -> bytes:
        self._require_root()
        path = self._root / key
        if not path.exists():
            raise FileNotFoundError(f"Key not found in local store: {key}")
        return path.read_bytes()

    def list_keys(self, prefix: str = "") -> list[str]:
        self._require_root()
        base = self._root / prefix if prefix else self._root
        if not base.exists():
            return []
        return [
            str(p.relative_to(self._root)).replace("\\", "/")
            for p in base.rglob("*")
            if p.is_file() and not p.name.endswith(".partial")
        ]

    def exists(self, key: str) -> bool:
        self._require_root()
        return (self._root / key).exists()

    def delete(self, key: str) -> None:
        self._require_root()
        (self._root / key).unlink(missing_ok=True)
