"""The config a computer gets when it changes where its history is saved.

Both shapes keep ``storage: local`` and the ``automatic_default`` marker, so
everything that treats the automatic history specially (auto-save on, no
"backend is newer" check, local wording) keeps doing so: each computer's
history is its own and nobody else writes to it (decision row 23). Every
other setting (tracked list, MCP sync, how many versions to keep, backups)
carries over unchanged.
"""

import copy
from pathlib import Path
from typing import Optional

from claude_cfg.config import (
    AUTOMATIC_DEFAULT_KEY,
    AUTOSAVE_KEY,
    DEFAULT_AUTOSAVE_KEEP,
    ENCRYPTION_KEY,
    KEY_FILE_SETTING,
    VERIFIER_KEY,
    configured_key_file,
    encryption_settings,
    is_automatic_default,
    is_autosave_enabled,
)
from claude_cfg.reading_keys import PASSPHRASE_SETTING
from claude_cfg.history_folder import HISTORY_FOLDER_KEY, HistoryFolderSettings
from claude_cfg.history_key_setup import PreparedKey
from claude_cfg.passphrase_verifier import create_verifier


def encryption_section(prepared: PreparedKey, reading_settings: Optional[dict] = None) -> dict:
    """``{"enabled": true, "key_file": ..., "passphrase_verifier": ...}`` for a
    key, else ``{"enabled": false}``. ``reading_settings`` (a key file, or a
    saved passphrase and its verifier) keep versions that stay encrypted in a
    history without encryption readable (:mod:`claude_cfg.reading_keys`).
    With a new key, the history's encrypted versions all open with it, so a
    saved passphrase from an earlier setup is not carried over."""
    if prepared.key_text is None:
        section: dict = {"enabled": False}
        section.update(reading_settings or {})
        return section
    return {
        "enabled": True,
        KEY_FILE_SETTING: str(prepared.key_file),
        VERIFIER_KEY: create_verifier(prepared.key_text),
    }


def drops_a_key(current: dict, updated: dict, tool_key_path: Path) -> bool:
    """Whether ``updated`` no longer holds a key ``current`` holds: a saved
    passphrase, or a key file other than the tool's own (which stays on
    disk and stays a reading key)."""
    old_section, new_section = encryption_settings(current), encryption_settings(updated)
    passphrase = old_section.get(PASSPHRASE_SETTING)
    if passphrase and new_section.get(PASSPHRASE_SETTING) != passphrase:
        return True
    key_file = configured_key_file(current)
    return key_file is not None and key_file != tool_key_path and configured_key_file(updated) != key_file


def _autosave_section(current: dict) -> dict:
    """Auto-save stays as the user had it on the automatic history; replacing
    a backend set up with ``init`` turns it on, since the new history is this
    computer's own."""
    section = dict(current.get(AUTOSAVE_KEY) or {}) if isinstance(current.get(AUTOSAVE_KEY), dict) else {}
    section.setdefault("keep", DEFAULT_AUTOSAVE_KEEP)
    section["enabled"] = is_autosave_enabled(current) if is_automatic_default(current) else True
    return section


def _base(current: dict, local_section: dict, encryption: dict) -> dict:
    updated = copy.deepcopy(current)
    updated["storage"] = "local"
    updated["local"] = local_section
    updated[ENCRYPTION_KEY] = encryption
    updated[AUTOSAVE_KEY] = _autosave_section(current)
    updated[AUTOMATIC_DEFAULT_KEY] = True
    updated.pop(HISTORY_FOLDER_KEY, None)
    return updated


def folder_config(current: dict, settings: HistoryFolderSettings, encryption: dict) -> dict:
    """``current`` switched to this computer's subfolder of a chosen folder."""
    local_section = {"path": str(settings.computer_folder), "create_missing": False}
    updated = _base(current, local_section, encryption)
    updated[HISTORY_FOLDER_KEY] = {"path": str(settings.folder), "computer_id": settings.computer_id}
    return updated


def default_history_config(current: dict, history_path: Path, encryption: dict) -> dict:
    """``current`` switched back to the default local history folder."""
    return _base(current, {"path": str(history_path)}, encryption)
