"""Whether this computer has been set up, and what to say when it has not.

Nothing is saved until the user has set the tool up (decision row 34). Set
up means a config file exists. Only ``init``, ``folder use`` and ``folder
use-default`` write one; no other command and no hook does. Before setup,
the commands that only read a folder or restore from another history work
with :func:`saved_or_unsaved_default`, the default config held in memory
and never saved, so a new computer can be restored before it is set up.

The messages name what the user can type: the setup slash command inside
the plugin, the shell commands that write a config under ``claude-cfg``
(decision row 17).
"""

from typing import Optional

from claude_cfg import config as cfg_mod
from claude_cfg.default_history import build_default_config
from claude_cfg.paths import config_file
from claude_cfg.program_name import (
    SETUP_SLASH_COMMAND,
    program_name,
    shell_command_hint,
    uses_slash_commands,
)


def is_set_up() -> bool:
    """True when a config file exists, whatever it says."""
    return config_file().exists()


def load_saved_config() -> Optional[dict]:
    """The saved config, or None before setup. An unreadable config raises."""
    try:
        return cfg_mod.load()
    except FileNotFoundError:
        return None


def saved_or_unsaved_default() -> dict:
    """The saved config, or before setup the default config, never written."""
    saved = load_saved_config()
    return saved if saved is not None else build_default_config()


def setup_hint() -> str:
    """How to set the tool up, as the user types it."""
    if uses_slash_commands():
        return f"Type {SETUP_SLASH_COMMAND} to choose where to save your history."
    return (
        f"To set it up, run `{shell_command_hint('folder use-default')}` to save it in this "
        f"tool's own folder, `{shell_command_hint('folder use <folder>')}` to save it in a "
        f"folder you choose, or `{shell_command_hint('init')}` to set up a sync backend."
    )


def not_set_up_status_text() -> str:
    """The first sentence of every not-set-up message."""
    return f"{program_name()} is not set up yet, so nothing is saved."


def not_set_up_message() -> str:
    """Why a command that needs a history refused, and how to set it up."""
    return f"{not_set_up_status_text()} {setup_hint()}"


def not_set_up_session_line() -> str:
    """The line session start shows, at most once a day, before setup."""
    return f"{program_name()} is installed but not set up, so nothing is saved. {setup_hint()}"
