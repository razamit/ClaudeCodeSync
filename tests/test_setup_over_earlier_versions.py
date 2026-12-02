"""Setup from nothing over what an earlier setup left (decision row 37).

Deleting ``config.json`` is the only way to start over, so the tool's own
history folder can still hold versions and ``state.json`` when there is no
config. A setup from nothing is a fresh start: ``folder use-default`` moves
that folder aside to ``history-earlier-<date>-<time>`` without opening a file
in it and starts a clean history; the old sync state is always dropped; and
``folder show`` only counts the earlier versions. ``folder use <path>`` is in
tests/test_setup_in_a_folder_from_nothing.py.
"""

import json
import os
from datetime import datetime
from pathlib import Path

import pytest

from claude_cfg import config as cfg_mod
from claude_cfg.cli import folder_commands, output
from claude_cfg.earlier_history_move import EarlierHistoryMove
from claude_cfg.history_key_file import write_new_key_file
from claude_cfg.paths import claude_dir, computer_id_file, config_dir, config_file, history_dir, history_key_file
from claude_cfg.paths import state_file
from claude_cfg.sync_state import SyncStateStore
from tests import earlier_versions_helpers as earlier
from tests.earlier_versions_helpers import PLAIN, SPOILED_KINDS, contents, invoke, leave_versions
from tests.sync_helpers import write_files


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 400)


@pytest.fixture(autouse=True)
def some_settings(isolated_home):
    write_files(claude_dir(), {"settings.json": '{"model": "opus"}'})


def _leave_two(monkeypatch, kind=PLAIN):
    return leave_versions(kind, ["folder", "use-default"], history_dir(), monkeypatch)


def _moved_folders():
    return sorted(config_dir().glob("history-earlier-*"))


def _real_rename():
    return os.rename


def test_folder_show_counts_the_earlier_versions_and_says_setup_keeps_them(monkeypatch):
    _leave_two(monkeypatch, earlier.KEY_GONE)
    code, text = invoke("folder", "show")
    assert code == 0
    assert text.splitlines()[:2] == [
        "claude-cfg is not set up yet, so nothing is saved.",
        f"This computer has 2 versions from an earlier setup, in {history_dir()}. "
        "Setting it up starts a new history and keeps them.",
    ]
    assert "encrypted" not in text and "key file" not in text
    document = json.loads(invoke("folder", "show", "--json")[1])
    assert (document["setup"], document["versions"], document["history_path"]) == ("none", 2, str(history_dir()))
    assert (document["encrypted"], document["key_file"], document["key_file_present"]) == (False, None, False)


def test_folder_show_with_an_empty_history_says_nothing_about_it():
    history_dir().mkdir(parents=True)
    document = json.loads(invoke("folder", "show", "--json")[1])
    assert (document["versions"], document["history_path"]) == (0, None)
    assert "earlier setup" not in invoke("folder", "show")[1]


def test_use_default_moves_the_earlier_versions_aside_and_starts_a_new_history(monkeypatch):
    left = _leave_two(monkeypatch)
    code, text = invoke("folder", "use-default")
    assert code == 0, text
    [moved] = _moved_folders()
    assert moved.name == f"history-earlier-{moved.name[-15:]}"
    datetime.strptime(moved.name[-15:], "%Y%m%d-%H%M%S")
    assert text.splitlines() == [
        f"History folder set: {history_dir()}",
        f"  Moved the 2 earlier version(s) on this computer to {moved}. They can still be restored from there.",
        "  Encrypted: no.",
        "  Automatic saving is on.",
        "  Saved version 1, the first version of your settings.",
    ]
    assert contents(moved) == left
    assert [p.name[:3] for p in earlier.version_paths(history_dir())] == ["001"]
    status = invoke("status")[1]
    assert "Last saved: version 1" in status and "Local changes: none." in status


@pytest.mark.parametrize("options", [[], ["--no-encrypt"], ["--encrypt"], ["--key-file"]])
@pytest.mark.parametrize("kind", SPOILED_KINDS)
def test_no_earlier_version_is_opened_so_none_can_block_the_setup(monkeypatch, tmp_path, kind, options):
    earlier.skip_unless_possible(kind)
    left = _leave_two(monkeypatch, kind)
    if options == ["--key-file"]:
        options = ["--key-file", tmp_path / "a key that opens none of them.key"]
        write_new_key_file(options[1])
    code, text = invoke("folder", "use-default", *options)
    assert code == 0, text
    [moved] = _moved_folders()
    assert f"  Moved the 2 earlier version(s) on this computer to {moved}." in text
    assert text.splitlines()[-1] == "  Saved version 1, the first version of your settings."
    assert contents(moved) == left


def test_an_empty_history_folder_is_used_as_it_is():
    (history_dir() / "snapshots").mkdir(parents=True)
    code, text = invoke("folder", "use-default")
    assert code == 0, text
    assert "earlier" not in text and _moved_folders() == []
    assert [p.name[:3] for p in earlier.version_paths(history_dir())] == ["001"]


def test_the_earlier_folder_gets_a_free_name_of_the_same_shape(tmp_path):
    folder = tmp_path / "history"
    taken = tmp_path / "history-earlier-20261202-101500"
    taken.mkdir()
    move = EarlierHistoryMove(folder, lambda: False, now=lambda: datetime(2026, 12, 2, 10, 15, 0))
    assert move.free_name() == tmp_path / "history-earlier-20261202-101501"


def test_a_setup_that_fails_after_the_move_puts_the_earlier_versions_back(monkeypatch):
    """The config is the last thing written, so failing to write it is the
    latest failure: the key file the setup made goes again, and the earlier
    versions are back where they were. The old sync state was dropped just
    before, as every setup from nothing drops it."""
    left = _leave_two(monkeypatch)

    def disk_full(cfg):
        raise OSError("disk full")

    monkeypatch.setattr(cfg_mod, "save", disk_full)
    code, text = invoke("folder", "use-default", "--encrypt")
    assert code == 1 and "disk full" in text
    assert _moved_folders() == []
    assert contents(history_dir()) == left
    assert not config_file().exists() and not history_key_file().exists() and not computer_id_file().exists()
    assert not state_file().exists()


def test_earlier_versions_that_cannot_be_put_back_are_named(monkeypatch):
    _leave_two(monkeypatch)
    rename = _real_rename()

    def no_way_back(source, destination):
        if Path(destination) == history_dir():
            raise PermissionError("not allowed")
        rename(source, destination)

    def disk_full(cfg):
        raise OSError("disk full")

    monkeypatch.setattr(os, "rename", no_way_back)
    monkeypatch.setattr(cfg_mod, "save", disk_full)
    code, text = invoke("folder", "use-default")
    [moved] = _moved_folders()
    assert code == 1
    assert f"disk full The earlier versions are in {moved}." in " ".join(text.split())
    assert not config_file().exists()


def test_a_move_that_fails_refuses_and_changes_nothing(monkeypatch):
    left = _leave_two(monkeypatch)
    state_before = state_file().read_bytes()
    rename = _real_rename()

    def refused(source, destination):
        if Path(source) == history_dir():
            raise PermissionError(13, "Permission denied")
        rename(source, destination)

    monkeypatch.setattr(os, "rename", refused)
    code, text = invoke("folder", "use-default")
    assert code == 1
    assert " ".join(text.split()) == (
        f"The earlier versions in {history_dir()} could not be moved aside to start a new history "
        "(Permission denied). Nothing was changed."
    )
    assert contents(history_dir()) == left and _moved_folders() == []
    assert not config_file().exists() and state_file().read_bytes() == state_before


@pytest.mark.parametrize("command", ["use-default", "use"])
def test_leftover_sync_state_is_always_dropped(monkeypatch, tmp_path, command):
    """With the save at setup failing, nothing writes a new state: the one
    an earlier setup left is gone."""
    _leave_two(monkeypatch)
    assert SyncStateStore(state_file()).load() is not None
    def no_save(cfg):
        raise RuntimeError("no save here")

    monkeypatch.setattr(folder_commands, "build_autosave_manager", no_save)
    target = [tmp_path] if command == "use" else []
    code, text = invoke("folder", command, *target, *(["--no-encrypt"] if target else []))
    assert code == 0, text
    assert text.splitlines()[-1] == (
        "  Your settings could not be saved yet (no save here). They will be saved at the next "
        "session start."
    )
    assert not state_file().exists()


def test_the_earlier_versions_can_be_restored_from_where_they_were_moved(monkeypatch):
    _leave_two(monkeypatch)
    assert invoke("folder", "use-default")[0] == 0
    [moved] = _moved_folders()
    code, text = invoke("history", "--from", moved)
    assert code == 0 and '"second"' in text, text
    scanned = json.loads(invoke("folder", "scan", config_dir(), "--json")[1])
    assert [history["path"] for history in scanned["histories"]] == [str(moved)]
    code, text = invoke("restore", "--from", moved, "--point", "2")
    assert code == 0 and "Version 2 restored" in text, text
    assert json.loads((claude_dir() / "settings.json").read_text()) == {"model": "sonnet"}
