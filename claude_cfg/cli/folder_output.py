"""Printing ``folder show``, ``folder scan`` and the result of a folder switch.

Folder paths and machine names come from the disk or from another
computer's index, so everything shown goes through :func:`shown`. The key
file's path is shown; the key never is. The JSON forms are for the setup
skill to read, so they are printed raw, one document, nothing else.
"""

import json
from pathlib import Path
from typing import List, Optional

from claude_cfg.cli.output import console, format_timestamp, shown
from claude_cfg.copied_settings_message import copied_settings_status_text
from claude_cfg.history_folder_manager import FolderSwitchResult
from claude_cfg.history_folder_status import SETUP_BACKEND, SETUP_FOLDER, FolderStatus
from claude_cfg.history_scan import KIND_ROOT, FoundHistory, ScanResult
from claude_cfg.passphrase import PASSPHRASE_ENV_VAR
from claude_cfg.program_name import command_hint, uses_slash_commands

ROOT_LABEL = "History at the top of this folder (made by `claude-cfg init`)"
KEY_FILE_ADVICE = (
    "Keep a copy of this file somewhere safe, such as a password manager: without it the "
    "history in the folder cannot be read."
)


def print_json(document: dict) -> None:
    """One JSON document on standard output, with no markup or wrapping."""
    console.file.write(json.dumps(document, indent=2, ensure_ascii=False) + "\n")


def _versions_text(count: Optional[int]) -> str:
    if count is None:
        return "unknown"
    return f"{count} version" if count == 1 else f"{count} versions"


def print_folder_status(status: FolderStatus) -> None:
    if status.setup == SETUP_FOLDER:
        console.print(f"History folder: {shown(status.history_folder)}")
    elif status.setup == SETUP_BACKEND:
        console.print(f"Saving to a backend set up with `claude-cfg init` (storage: {shown(status.storage)}).")
    else:
        console.print("History folder: the default local folder")
    if status.history_path is not None:
        console.print(f"This computer's history: {shown(status.history_path)}")
    console.print(f"This computer's id: {shown(status.computer_id or 'not made yet')}")
    if status.encrypted:
        present = "" if status.key_file_present else " [red](missing)[/red]"
        console.print(f"Encrypted: yes, key file {shown(status.key_file)}{present}")
    else:
        console.print("Encrypted: no")
    console.print(f"Versions: {_versions_text(status.versions)}")
    console.print(f"Automatic saving: {'on' if status.autosave_on else 'off'}")
    if status.problem:
        console.print(f"[yellow]Not available: {shown(status.problem)}.[/yellow]")
    if status.copied_from_another_computer:
        console.print(f"[yellow]{shown(copied_settings_status_text())}[/yellow]")


def _history_line(found: FoundHistory) -> str:
    label = ROOT_LABEL if found.kind == KIND_ROOT else f"[cyan]{shown(found.computer_id)}[/cyan]"
    name = f" ({shown(found.computer_name)})" if found.kind != KIND_ROOT else ""
    mine = " [bold]this computer[/bold]" if found.this_computer else ""
    parts = [_versions_text(found.versions)]
    if found.newest_version is not None:
        parts.append(f"newest is version {found.newest_version}, saved {format_timestamp(found.newest_timestamp)}")
    if found.encrypted_versions:
        parts.append("encrypted" if found.encrypted else f"{found.encrypted_versions} encrypted")
    else:
        parts.append("not encrypted")
    if found.empty_files:
        parts.append(f"[yellow]{found.empty_files} not downloaded or empty[/yellow]")
    return f"{label}{name}{mine}: " + ", ".join(parts)


def _print_skipped(skipped_folders: int) -> None:
    if skipped_folders:
        console.print(
            f"Left out {skipped_folders} folder(s) that hold a history but are not named like a "
            "computer, such as a copy made by a sync conflict."
        )


def print_scan(folder: Path, scanned: ScanResult, parent_hint: Optional[Path] = None) -> None:
    """``parent_hint``: the parent folder, when ``folder`` looks like one
    computer's history rather than the folder that holds them."""
    if not scanned.histories:
        console.print(f"No history found in {shown(folder)}.")
        _print_skipped(scanned.skipped_folders)
        return
    console.print(f"Histories in {shown(folder)}:")
    for found in scanned.histories:
        console.print(f"  {_history_line(found)}")
        console.print(f"    [dim]{shown(found.path)}[/dim]")
    _print_skipped(scanned.skipped_folders)
    if parent_hint is not None:
        console.print(
            "This folder looks like the history of one computer. To see every computer's "
            f"history, scan its parent folder, {shown(parent_hint)}."
        )


def _copy_lines(result: FolderSwitchResult) -> List[str]:
    report, previous = result.copy, result.previous_history_path
    if result.not_copied_from is not None:
        return [f"The versions in {shown(result.not_copied_from)} were not copied. They stay in that folder, unchanged."]
    if report is None and previous == result.history_path:
        return ["Nothing was copied: the history stays in the same folder."]
    if report is None:
        return ["Nothing was copied: the versions on that backend stay where they are."]
    lines = [f"Copied {report.copied} version(s)." if report.copied else "There were no versions to copy."]
    if report.already_there:
        lines.append(f"{report.already_there} version(s) were already there and were left as they are.")
    if previous is not None and report.copied:
        lines.append(f"The previous history stays where it was: {shown(previous)}")
    if report.left_plain:
        lines.append(
            f"{report.left_plain} earlier version(s) in this folder are not encrypted and stay "
            "that way; restoring one of them needs --allow-plain."
        )
    if report.left_encrypted:
        lines.append(f"{report.left_encrypted} earlier version(s) in this folder stay encrypted.")
    return lines


def _other_computer_hint() -> str:
    if uses_slash_commands():
        return f"To set up another computer, type {command_hint('folder use')} there and give it a copy of this file."
    return f"To set up another computer, run `{command_hint('folder use <folder> --key-file <copy>')}` there."


def _key_lines(result: FolderSwitchResult) -> List[str]:
    if not result.encrypted:
        return ["Encrypted: no."]
    if result.key_copied_from is not None:
        made = f"the key from {shown(result.key_copied_from)}, kept on this computer at"
    else:
        made = "a new key file:" if result.key_created else "the key file:"
    return [f"Encrypted with {made} {shown(result.key_file)}", KEY_FILE_ADVICE, _other_computer_hint()]


def print_switch_result(result: FolderSwitchResult, heading: str) -> None:
    if result.unchanged:
        console.print(f"Already saving to {shown(result.history_path)}. Nothing was changed.")
        return
    console.print(f"[green]{heading}: {shown(result.history_path)}[/green]")
    if result.replaced_backend:
        console.print(f"  Replaced the backend set up with `claude-cfg init` (storage: {shown(result.replaced_backend)}).")
    if result.config_backup is not None:
        console.print(f"  A copy of the old config is at {shown(result.config_backup)}. It keeps the settings this switch replaced.")
    for line in _copy_lines(result) + _key_lines(result):
        console.print(f"  {line}")
    if result.needs_passphrase_variable:
        console.print(f"  The earlier versions in this folder open only while {PASSPHRASE_ENV_VAR} is set.")
    console.print(f"  Automatic saving is {'on' if result.autosave_on else 'off'}.")
