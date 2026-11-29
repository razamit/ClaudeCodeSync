"""The ``--from`` and ``--key-file`` options of history, diff and restore."""

from typing import Optional

import typer

from claude_cfg.cli.output import console, shown
from claude_cfg.other_history import OtherHistory

FROM_OPTION = typer.Option(
    None,
    "--from",
    help="Read another history instead of this computer's own: a folder that `folder scan` "
    "lists, such as another computer's subfolder. It is never written to.",
)
FROM_KEY_FILE_OPTION = typer.Option(
    None, "--key-file", help="A copy of the key file of an encrypted history given with --from."
)


def other_history_from(cfg: dict, raw_from: Optional[str], raw_key_file: Optional[str]) -> Optional[OtherHistory]:
    """The history to read instead of this computer's, or None for its own.

    Naming this computer's own history with ``--from`` is the same as leaving
    it out. ``--key-file`` alone is a usage error.
    """
    if raw_from is None:
        if raw_key_file is not None:
            raise typer.BadParameter("--key-file is used together with --from.")
        return None
    other = OtherHistory.from_options(raw_from, raw_key_file)
    return None if other.is_history_of(cfg) else other


def print_reading_line(other: Optional[OtherHistory]) -> None:
    if other is not None:
        console.print(f"[dim]Reading another history: {shown(other.path)} (never written to).[/dim]")


def print_restored_from_line(other: Optional[OtherHistory]) -> None:
    if other is not None:
        console.print(
            f"  Restored from {shown(other.path)}. This computer's own history was not changed; "
            "the next save records these settings as a new version here."
        )
