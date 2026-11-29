"""Building histories on disk the way computers and ``init`` leave them."""

from pathlib import Path
from typing import Optional

from claude_cfg import snapshot as snap
from claude_cfg.encryption import PassphraseCipher
from claude_cfg.providers.local import LocalProvider
from claude_cfg.snapshot_index import SnapshotEntry
from claude_cfg.snapshot_store import SnapshotStore
from tests.sync_helpers import write_files


def save_versions(
    history_root: Path,
    source_dir: Path,
    messages: list,
    key_text: Optional[str] = None,
) -> list:
    """Save one version per message from ``source_dir`` into ``history_root``,
    encrypted with ``key_text`` when given. Returns the stored entries."""
    provider = LocalProvider({"local": {"path": str(history_root)}})
    cipher = PassphraseCipher(key_text) if key_text else None
    store = SnapshotStore(provider, write_cipher=cipher, read_cipher=cipher)
    entries: list[SnapshotEntry] = []
    for index, message in enumerate(messages):
        write_files(source_dir, {"settings.json": f'{{"version": {index + 1}}}'})
        stored = store.store_zip(
            lambda snapshot_id: snap.create_zip(["settings.json"], source_dir, snapshot_id, message)
        )
        entries.append(stored.entry)
    return entries
