"""Shared console and the formatting of command results."""

from typing import Optional

from rich.console import Console
from rich.markup import escape
from rich.table import Table

from claude_cfg.change_summary import change_text
from claude_cfg.command_wording import CommandWording, wording_for
from claude_cfg.display_text import printable_text
from claude_cfg.program_name import command_hint, terminal_command_text
from claude_cfg.time_display import LocalTimeFormatter

class PipeFriendlyConsole(Console):
    """A console that never hard-wraps when its output is not a terminal.

    The plugin's skills have Claude read this output and pass paths back as
    ``--only`` values, so a path split across two lines breaks that. When
    the output is piped, ``print`` soft-wraps: each line goes out whole and
    the reader wraps it. Tables still lay themselves out to the width. In a
    terminal rich wraps as usual, unless soft wrap was asked for explicitly.
    """

    @property
    def soft_wrap(self) -> bool:
        return self._soft_wrap_requested or not self.is_terminal

    @soft_wrap.setter
    def soft_wrap(self, requested: bool) -> None:
        self._soft_wrap_requested = requested


console = PipeFriendlyConsole()

# Replaced in tests to fix the clock and the time zone.
time_formatter = LocalTimeFormatter()

_SUMMARY_LIMIT = 5


def shown(text: object) -> str:
    """Backend-supplied text, ready to put in a console markup string: hidden
    and control characters removed, rich markup escaped."""
    return escape(printable_text(text))


def format_timestamp(timestamp: str) -> str:
    """A stored UTC timestamp as local, relative text such as
    ``2 hours ago (today 18:11)``, ready for markup."""
    return shown(time_formatter.describe(timestamp))


def print_error(message: str) -> None:
    """An error in red. Its own line breaks stay, since a message may list
    items on lines of their own, but every line is cleaned like backend
    text: an error can quote a snapshot member name or a backend reply."""
    cleaned = "\n".join(printable_text(line) for line in str(message).split("\n"))
    console.print(f"[red]{escape(cleaned)}[/red]")


def print_push_result(result: dict, wording: Optional[CommandWording] = None) -> None:
    wording = wording or wording_for(None)
    size_kb = result["size_bytes"] / 1024
    console.print(
        f"[green]{wording.version_label(result['id'])} {wording.saved_word} "
        f"{format_timestamp(result['timestamp'])}, "
        f"{result['file_count']} files, {size_kb:.1f} KB[/green]"
    )
    for name in result.get("not_saved") or []:
        console.print(
            f"  [yellow]Not saved: {shown(name)}, Windows cannot hold this name in a version.[/yellow]"
        )
    if not result.get("encrypted") and not wording.history_on_this_machine:
        print_unencrypted_notice(wording)
    if result.get("index_updated") is False:
        console.print(
            "[dim]The snapshot is stored, but the index cache could not be "
            "updated. Listing still works and the cache is fixed on the next push.[/dim]"
        )


def print_unencrypted_notice(wording: Optional[CommandWording] = None) -> None:
    """For a backend set up with ``init``. The automatic local history stays
    on this machine, so the notice is left out there. ``config encrypt``
    asks for a passphrase, so the plugin names the terminal command."""
    wording = wording or wording_for(None)
    noun, future = ("version", "saves") if wording.local_words else ("snapshot", "pushes")
    console.print(
        f"[dim]This {noun} is not encrypted. Run {escape(terminal_command_text('config encrypt'))} "
        f"to encrypt future {future}.[/dim]"
    )


def print_restore_result(result: dict, wording: Optional[CommandWording] = None) -> None:
    """A finished restore. The sign-in reminder shows only for a snapshot taken
    on another machine, since credentials never travel with it."""
    wording = wording or wording_for(None)
    console.print(
        f"[green]{wording.version_label(result['id'])} restored: {result.get('created', 0)} created, "
        f"{result.get('overwritten', 0)} overwritten, {result.get('deleted', 0)} deleted, "
        f"{result.get('unchanged', 0)} unchanged[/green]"
    )
    console.print(f"  {wording.saved_word.capitalize()}: {format_timestamp(result['timestamp'])}")
    _print_message_line(result, wording)
    _print_partial_lines(result, wording)
    _print_backup_lines(result, wording)
    _print_platform_adaptation(result)
    if result.get("from_other_machine", True):
        console.print(
            "  [yellow]Credentials are never synced. Run [bold]claude[/bold] "
            "to sign in again.[/yellow]"
        )


def _print_message_line(result: dict, wording: CommandWording) -> None:
    """The version's message: in local wording as "What changed", the way
    the history list shows it."""
    if wording.local_words:
        text = change_text(result.get("message", ""), bool(result.get("automatic")))
        console.print(f"  What changed: {shown(text)}")
    elif result.get("message"):
        console.print(f"  Message: {shown(result['message'])}")


def _print_partial_lines(result: dict, wording: CommandWording) -> None:
    """For ``--only``: what was restored, and why the sync state stays."""
    only_paths = result.get("only_paths")
    if not only_paths:
        return
    console.print(f"  Only: {shown(', '.join(only_paths))}")
    if not _changed_any_file(result):
        return
    console.print(
        f"  [dim]Only part of {wording.version_noun(result['id'])} was restored, so this machine "
        f"is not marked as matching it. The next {wording.save_verb} records the mix as a new "
        f"{'version' if wording.local_words else 'snapshot'}.[/dim]"
    )


def _changed_any_file(result: dict) -> bool:
    return any(result.get(count, 0) for count in ("created", "overwritten", "deleted"))


def _print_backup_lines(result: dict, wording: CommandWording) -> None:
    if result.get("kept_local"):
        console.print(
            f"  [dim]Kept {result['kept_local']} file(s) that exist only on this machine "
            f"({escape(wording.extras_removal_text(already_done=True))}).[/dim]"
        )
    reasons = result.get("refused_delete_reasons") or {}
    without_reason = [p for p in result.get("refused_deletes") or [] if p not in reasons]
    if without_reason:
        console.print(
            f"  [yellow]Skipped deleting {len(without_reason)} file(s) that are "
            "excluded, outside the tracked folders, or behind a symlink.[/yellow]"
        )
    for relative_path, reason in reasons.items():
        console.print(f"  [yellow]Did not delete {shown(relative_path)}, {shown(reason)}.[/yellow]")
    if result.get("backup_dir"):
        console.print(
            f"  [dim]Replaced files backed up to {escape(result['backup_dir'])}. "
            f"{wording.run_word} `{escape(command_hint('undo'))}` to revert this "
            f"{wording.restore_verb}.[/dim]"
        )
    else:
        console.print("  [dim]Nothing changed, so no backup was made.[/dim]")


def _print_platform_adaptation(result: dict) -> None:
    source, target = result.get("source_platform"), result.get("target_platform")
    launcher = result.get("python_launcher")
    if source and target and source != target:
        detail = "paths re-tokenized"
        if launcher:
            detail += f", python commands → {launcher}"
        console.print(f"  [dim]Adapted {shown(source)} → {shown(target)} ({shown(detail)}).[/dim]")
    if result.get("is_wsl"):
        console.print(
            "  [yellow]WSL detected: this is the Linux home, distinct from any "
            "Windows-native ~/.claude.[/yellow]"
        )


def print_snapshot_table(snapshots: list[dict], show_keys: bool = False) -> None:
    """The sync-backend table: id, local time, message, machine, encryption."""
    table = Table(show_header=True, header_style="bold")
    table.add_column("ID", style="cyan", width=4)
    table.add_column("Timestamp")
    table.add_column("Message", width=30)
    table.add_column("Machine")
    table.add_column("Encrypted")
    if show_keys:
        table.add_column("Key")
    for snapshot in snapshots:
        row = [
            str(snapshot["id"]),
            format_timestamp(snapshot["timestamp"]),
            shown(snapshot.get("message", "")),
            shown(snapshot.get("machine", "")),
            "yes" if snapshot.get("encrypted") else "no",
        ]
        if show_keys:
            row.append(shown(snapshot.get("key", "")))
        table.add_row(*row)
    console.print(table)


def print_snapshot_summary(snapshots: list[dict]) -> None:
    """A short newest-first list, used by the init wizard."""
    console.print(f"\n[bold]This backend already has {len(snapshots)} snapshot(s):[/bold]")
    for snapshot in snapshots[:_SUMMARY_LIMIT]:
        console.print(
            f"  [cyan]#{snapshot['id']}[/cyan]  {format_timestamp(snapshot['timestamp'])}"
            f"  {shown(snapshot.get('message', ''))}"
            f"  [dim]{shown(snapshot.get('machine', ''))}[/dim]"
        )
    if len(snapshots) > _SUMMARY_LIMIT:
        console.print(f"  [dim]…and {len(snapshots) - _SUMMARY_LIMIT} more[/dim]")
