"""The ``--from`` and ``--key-file`` options of history, diff and restore."""

from typing import Optional

import typer
from rich.markup import escape

from claude_cfg.cli.command_context import load_config_or_exit
from claude_cfg.cli.output import console, shown
from claude_cfg.other_history import OtherHistory
from claude_cfg.setup_gate import is_set_up, not_set_up_status_text, setup_hint

FROM_OPTION = typer.Option(
    None,
    "--from",
    help="Read another history instead of this computer's own: a folder that `folder scan` "
    "lists, such as another computer's subfolder. It is never written to.",
)
FROM_KEY_FILE_OPTION = typer.Option(
    None, "--key-file", help="A copy of the key file of an encrypted history given with --from."
)


def reject_key_file_without_from(raw_from: Optional[str], raw_key_file: Optional[str]) -> None:
    """``--key-file`` alone is a usage error, reported before anything else."""
    if raw_from is None and raw_key_file is not None:
        raise typer.BadParameter("--key-file is used together with --from.")


def config_for_reading(raw_from: Optional[str], raw_key_file: Optional[str]) -> dict:
    """The config for history, diff and restore. Reading another history with
    ``--from`` works before setup, with the default config in memory, so a
    new computer can be restored from a folder first (decision row 34);
    without ``--from`` the command needs this computer's history."""
    reject_key_file_without_from(raw_from, raw_key_file)
    return load_config_or_exit(unsaved_default_allowed=raw_from is not None)


def other_history_from(cfg: dict, raw_from: Optional[str], raw_key_file: Optional[str]) -> Optional[OtherHistory]:
    """The history to read instead of this computer's, or None for its own.

    Naming this computer's own history with ``--from`` is the same as leaving
    it out. Before setup this computer has no history of its own, so every
    ``--from`` is another history. ``--key-file`` alone is a usage error.
    """
    reject_key_file_without_from(raw_from, raw_key_file)
    if raw_from is None:
        return None
    other = OtherHistory.from_options(raw_from, raw_key_file)
    return None if is_set_up() and other.is_history_of(cfg) else other


def print_reading_line(other: Optional[OtherHistory]) -> None:
    if other is not None:
        console.print(f"[dim]Reading another history: {shown(other.path)} (never written to).[/dim]")


def print_restored_from_line(other: Optional[OtherHistory]) -> None:
    if other is None:
        return
    if not is_set_up():
        console.print(
            f"  Restored from {shown(other.path)}. {escape(not_set_up_status_text())} "
            f"{escape(setup_hint())}"
        )
        return
    console.print(
        f"  Restored from {shown(other.path)}. This computer's own history was not changed; "
        "the next save records these settings as a new version here."
    )
