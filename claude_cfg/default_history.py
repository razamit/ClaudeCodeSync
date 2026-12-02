"""The local history in the tool's own folder, the plugin's own folder.

``folder use-default`` writes this config when the user chooses it at
setup: snapshots go to ``<config dir>/history`` on this machine, the
default tracked list, no encryption, no MCP server sync, and auto-save on.
Nothing writes it by itself any more (decision row 34). Before setup, the
commands that work without one use it in memory only
(:mod:`claude_cfg.setup_gate`). The config carries ``automatic_default:
true`` so ``init`` and ``status`` can tell it apart from a backend set up
with ``init``.
"""

from pathlib import Path
from typing import Optional

from claude_cfg.config import (
    AUTOMATIC_DEFAULT_KEY,
    AUTOSAVE_KEY,
    DEFAULT_AUTOSAVE_KEEP,
    DEFAULT_TRACKED,
    ENCRYPTION_KEY,
    MCP_SERVERS_KEY,
    is_automatic_default,
)
from claude_cfg.paths import history_dir
from claude_cfg.providers.local import LocalProvider
from claude_cfg.snapshot_keys import SNAPSHOT_PREFIX, parse_snapshot_key


def build_default_config() -> dict:
    """The automatic local-history config for this machine."""
    return {
        "storage": "local",
        "local": {"path": str(history_dir())},
        "tracked": list(DEFAULT_TRACKED),
        ENCRYPTION_KEY: {"enabled": False},
        MCP_SERVERS_KEY: {"enabled": False},
        AUTOSAVE_KEY: {"enabled": True, "keep": DEFAULT_AUTOSAVE_KEEP},
        AUTOMATIC_DEFAULT_KEY: True,
    }


def existing_local_history(cfg: Optional[dict]) -> Optional[tuple[Path, int]]:
    """The automatic history's folder and how many versions it holds, when
    ``cfg`` is the automatic default and the folder has at least one."""
    if not cfg or not is_automatic_default(cfg):
        return None
    local_section = cfg.get("local")
    if not isinstance(local_section, dict) or not local_section.get("path"):
        return None
    folder = Path(str(local_section["path"])).expanduser()
    if not folder.is_dir():
        return None
    keys = LocalProvider(cfg).list_keys(SNAPSHOT_PREFIX)
    count = sum(1 for key in keys if parse_snapshot_key(key) is not None)
    return (folder, count) if count else None
