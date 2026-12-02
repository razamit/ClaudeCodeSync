"""What the user is told when this tool folder was copied from another computer.

The how-to part names the setup skill inside the plugin and the shell
command elsewhere, the same way the "history folder not available" notice
does (:func:`claude_cfg.session_hook_lines.folder_unavailable_line`).
"""

from claude_cfg.program_name import command_hint, program_name, shell_command_hint, uses_slash_commands

COPIED_SETTINGS_TEXT = (
    "This computer's config-history settings were copied from another computer, so nothing "
    "was saved: both would write to the same history. Run setup again on this computer to "
    "give it its own."
)
COPIED_SETTINGS_STATUS_TEXT = (
    "This computer's config-history settings were copied from another computer, so nothing "
    "is saved until setup runs again on this computer to give it its own history."
)


def setup_again_text() -> str:
    """Where setup is: the skill inside the plugin, else ``folder use``."""
    if uses_slash_commands():
        return f"To do that, type {command_hint('folder use')}."
    return f"To do that, run: {shell_command_hint('folder use <folder>')}"


def copied_settings_text() -> str:
    """One line for a save that was refused."""
    return f"{COPIED_SETTINGS_TEXT} {setup_again_text()}"


def copied_settings_line() -> str:
    """The session-start notice, starting with the program name like the others."""
    return f"{program_name()}: {copied_settings_text()}"


def copied_settings_status_text() -> str:
    """One line for ``folder show``."""
    return f"{COPIED_SETTINGS_STATUS_TEXT} {setup_again_text()}"
