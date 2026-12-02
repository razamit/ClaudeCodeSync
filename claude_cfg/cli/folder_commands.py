"""``folder show``, ``folder scan``, ``folder use`` and ``folder use-default``.

Every answer is an option, so none of these ever prompts and the setup skill
can run them from Claude's shell. ``show`` and ``scan`` only read.
"""

from typing import Optional

import typer

from claude_cfg import config as cfg_mod
from claude_cfg import core
from claude_cfg.autosave_setup import build_autosave_manager
from claude_cfg.cli.command_context import reported_errors
from claude_cfg.cli.output import console
from claude_cfg.cli.folder_output import print_folder_status, print_json, print_scan, print_setup_save
from claude_cfg.cli.folder_output import print_switch_result
from claude_cfg.computer_id import ComputerIdStore
from claude_cfg.config_backup import ConfigFileBackup
from claude_cfg.earlier_history import count_local_versions, find_earlier_versions
from claude_cfg.exclusive_lock import ExclusiveFileLock
from claude_cfg.folder_switch_result import FolderSwitchResult
from claude_cfg.history_folder import local_history_path, looks_like_computer_history, resolve_existing_folder
from claude_cfg.history_folder_manager import HistoryFolderDependencies, HistoryFolderManager
from claude_cfg.history_folder_status import FolderStatus, not_set_up_status, read_folder_status
from claude_cfg.history_key_setup import FolderEncryptionChoice, HistoryKeySetup
from claude_cfg.history_scan import HistoryScanManager
from claude_cfg.machine_binding import build_machine_binding
from claude_cfg.machine_bound_folder_switch import MachineBoundFolderSwitch
from claude_cfg.paths import (
    autosave_lock_file,
    computer_id_file,
    config_file,
    history_dir,
    history_key_file,
    state_file,
)
from claude_cfg.providers import get_provider
from claude_cfg.save_at_setup import SaveAtSetup
from claude_cfg.setup_gate import is_set_up, load_saved_config, saved_or_unsaved_default
from claude_cfg.sync_state import SyncStateStore

folder_app = typer.Typer(
    help="Choose where the history is saved, such as a folder synced by Google Drive.",
    pretty_exceptions_show_locals=False,
)

JSON_OPTION = typer.Option(False, "--json", help="Print one JSON document instead of text.")
ENCRYPT_OPTION = typer.Option(False, "--encrypt", help="Encrypt with a key file the tool makes (or the one it already made).")
NO_ENCRYPT_OPTION = typer.Option(False, "--no-encrypt", help="Do not encrypt.")
KEY_FILE_OPTION = typer.Option(
    None, "--key-file", help="Encrypt with this key file, a copy from another computer. It is copied into the tool's folder."
)
REPLACE_BACKEND_OPTION = typer.Option(
    False, "--replace-backend", help="Replace a backend set up with `claude-cfg init`. Its versions are not copied."
)
NO_COPY_OPTION = typer.Option(
    False,
    "--no-copy",
    help="Switch without copying the versions back, such as when the chosen folder is not "
    "available. They stay in that folder.",
)


def _given_choice(encrypt: bool, no_encrypt: bool, key_file: Optional[str]) -> Optional[FolderEncryptionChoice]:
    """The encryption answer, or None when no encryption option was given."""
    if not encrypt and not no_encrypt and key_file is None:
        return None
    return _choice(encrypt, no_encrypt, key_file)


def _choice(encrypt: bool, no_encrypt: bool, key_file: Optional[str], default=None) -> FolderEncryptionChoice:
    try:
        return FolderEncryptionChoice.from_options(encrypt, no_encrypt, key_file, default)
    except ValueError as error:
        raise typer.BadParameter(str(error)) from None


def _source_store(cfg: dict):
    return core.build_snapshot_store(cfg, get_provider(cfg), allow_plain=True, never_prompt=True)


def build_folder_manager(id_store: Optional[ComputerIdStore] = None) -> HistoryFolderManager:
    return HistoryFolderManager(
        HistoryFolderDependencies(
            load_config=saved_or_unsaved_default,
            save_config=cfg_mod.save,
            state_store=SyncStateStore(state_file()),
            id_store=id_store or ComputerIdStore(computer_id_file()),
            key_setup=HistoryKeySetup(history_key_file()),
            default_history_path=history_dir(),
            source_store=_source_store,
            switch_lock=ExclusiveFileLock(autosave_lock_file()),
            config_backup=ConfigFileBackup(config_file()),
            is_set_up=is_set_up,
            read_saved_config=cfg_mod.load,
        )
    )


def _versions_in(cfg: dict) -> int:
    """How many versions ``cfg``'s local history holds, by file name."""
    path = local_history_path(cfg)
    return count_local_versions(path) if path is not None else 0


def _report_switch(result: FolderSwitchResult, heading: str, first_setup: bool) -> None:
    """Print what the switch did, then, after a setup from nothing, save at
    once (decision row 37 point 4) and add a line about that save. The
    report comes first, so an interrupted save still leaves it on the
    screen (decision row 38 point 3)."""
    print_switch_result(result, heading)
    console.file.flush()
    if first_setup:
        save = SaveAtSetup(cfg_mod.load, lambda cfg: build_autosave_manager(cfg).run(), _versions_in)
        print_setup_save(save.save_after(result))


def _current_folder_status() -> FolderStatus:
    """The status of the saved config, or "none" before setup."""
    computer_id = ComputerIdStore(computer_id_file()).load()
    cfg = load_saved_config()
    if cfg is None:
        return not_set_up_status(computer_id, find_earlier_versions(history_dir()))
    copied = build_machine_binding().settings_copied(cfg)
    return read_folder_status(cfg, computer_id, copied)


@folder_app.command("show")
def folder_show(as_json: bool = JSON_OPTION) -> None:
    """Show where the history is saved, this computer's id and the key file's path. Changes nothing."""
    with reported_errors():
        status = _current_folder_status()
    if as_json:
        print_json(status.to_dict())
    else:
        print_folder_status(status)


def _this_computer_id() -> Optional[str]:
    """This computer's id for marking its history, or None when the tool
    folder was copied here: the id then names the other computer's subfolder."""
    if build_machine_binding().copied_here():
        return None
    return ComputerIdStore(computer_id_file()).load()


@folder_app.command("scan")
def folder_scan(
    folder: str = typer.Argument(..., help="The folder to look in, such as your Google Drive backup folder."),
    as_json: bool = JSON_OPTION,
) -> None:
    """List the histories in a folder, one per computer. Changes nothing and creates nothing."""
    with reported_errors():
        resolved = resolve_existing_folder(folder)
        scanned = HistoryScanManager(_this_computer_id()).scan(resolved)
    parent_hint = resolved.parent if looks_like_computer_history(resolved) else None
    if as_json:
        document = {
            "folder": str(resolved),
            "histories": [found.to_dict() for found in scanned.histories],
            "skipped_folders": scanned.skipped_folders,
        }
        if parent_hint is not None:
            document["parent_hint"] = str(parent_hint)
        print_json(document)
    else:
        print_scan(resolved, scanned, parent_hint)


@folder_app.command("use")
def folder_use(
    folder: str = typer.Argument(..., help="An existing folder; this computer's history goes into a subfolder of it."),
    encrypt: bool = ENCRYPT_OPTION,
    no_encrypt: bool = NO_ENCRYPT_OPTION,
    key_file: Optional[str] = KEY_FILE_OPTION,
    replace_backend: bool = REPLACE_BACKEND_OPTION,
) -> None:
    """Save this computer's history in its own subfolder of FOLDER, copying the versions saved so far.
    Before setup it starts a new history there and copies nothing, moving versions an earlier setup
    left in this tool's own folder aside."""
    choice = _choice(encrypt, no_encrypt, key_file)
    first_setup = not is_set_up()
    with reported_errors():
        result = MachineBoundFolderSwitch(build_folder_manager).use_folder(folder, choice, replace_backend)
    _report_switch(result, "History folder set", first_setup)


@folder_app.command("use-default")
def folder_use_default(
    encrypt: bool = ENCRYPT_OPTION,
    no_encrypt: bool = NO_ENCRYPT_OPTION,
    key_file: Optional[str] = KEY_FILE_OPTION,
    replace_backend: bool = REPLACE_BACKEND_OPTION,
    no_copy: bool = NO_COPY_OPTION,
) -> None:
    """Save the history in this tool's own folder on this computer, not encrypted unless asked.
    Before setup this sets the tool up with a new history, moving versions an earlier setup left
    there aside; after it, it goes back to that folder, copying the versions saved so far."""
    choice = _given_choice(encrypt, no_encrypt, key_file)
    first_setup = not is_set_up()
    with reported_errors():
        result = MachineBoundFolderSwitch(build_folder_manager).use_default(choice, replace_backend, copy_versions=not no_copy)
    heading = "History folder set" if first_setup else "Back to the default history folder"
    _report_switch(result, heading, first_setup)
