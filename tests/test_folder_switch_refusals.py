"""A folder switch refuses, changing nothing, when a version already in the
target is damaged, when the current history holds a damaged version, when
another computer's subfolder is chosen, or while an auto-save runs."""

import json

import pytest
from typer.testing import CliRunner

from claude_cfg import history_copy
from claude_cfg import snapshot as snap
from claude_cfg.cli import app, output
from claude_cfg.computer_id import ComputerIdStore
from claude_cfg.folder_switch_guard import SWITCH_BUSY_MESSAGE
from claude_cfg.history_copy import HistoryCopyManager
from claude_cfg.paths import autosave_lock_file, claude_dir, computer_id_file, config_file, history_dir
from tests.folder_helpers import save_versions
from tests.setup_helpers import set_up_default_history
from tests.sync_helpers import read_tree, write_files


@pytest.fixture(autouse=True)
def set_up_default_history_here(isolated_home):
    """Every test here starts on a computer set up with the default local
    history, as ``folder use-default`` leaves it: nothing is saved before
    setup (decision row 34)."""
    set_up_default_history()


runner = CliRunner()


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 400)


def _run(*arguments):
    result = runner.invoke(app, [str(a) for a in arguments])
    return result.exit_code, " ".join(result.output.split())


def _folder(tmp_path, name="drive"):
    folder = tmp_path / name
    folder.mkdir()
    return folder


def _save(value, message):
    write_files(claude_dir(), {"settings.json": json.dumps({"v": value})})
    assert _run("save", message)[0] == 0


def _local_path():
    return json.loads(config_file().read_text())["local"]["path"]


@pytest.mark.parametrize("damage", ["empty", "cut short"])
def test_a_damaged_version_already_in_the_target_stops_the_switch(tmp_path, damage):
    drive = _folder(tmp_path)
    _save(1, "first")
    assert _run("folder", "use", drive, "--no-encrypt")[0] == 0
    assert _run("folder", "use-default")[0] == 0
    copy = next((drive / computer_id_file().read_text().strip() / "snapshots").iterdir())
    original = copy.read_bytes()
    copy.write_bytes(b"" if damage == "empty" else original[: len(original) // 2])
    code, text = _run("folder", "use", drive, "--no-encrypt")
    assert code == 1
    assert text == (
        "Version 1 is already in the target, but that file is damaged or not the same as this "
        "computer's version 1. Nothing was switched."
    )
    assert _local_path() == str(history_dir())


def test_a_different_version_already_in_the_target_under_the_same_name_stops_the_switch(tmp_path):
    drive = _folder(tmp_path)
    _save(1, "first")
    assert _run("folder", "use", drive, "--encrypt")[0] == 0
    assert _run("folder", "use-default")[0] == 0
    local_copy = next((history_dir() / "snapshots").iterdir())
    write_files(tmp_path / "other", {"settings.json": '{"v": "swapped"}'})
    local_copy.write_bytes(snap.create_zip(["settings.json"], tmp_path / "other", 1, "first"))
    code, text = _run("folder", "use", drive, "--encrypt")
    assert code == 1 and text.endswith("Nothing was switched.") and "not the same" in text
    assert _local_path() == str(history_dir())


def test_a_cut_short_version_in_the_current_history_stops_the_switch(tmp_path):
    drive = _folder(tmp_path)
    _save(1, "first")
    version = next((history_dir() / "snapshots").iterdir())
    version.write_bytes(version.read_bytes()[: version.stat().st_size // 2])
    code, text = _run("folder", "use", drive, "--encrypt")
    assert code == 1
    assert text.startswith("Version 1 could not be read from the current history:")
    assert text.endswith("Nothing was switched.")
    assert _local_path() == str(history_dir())
    assert list(drive.iterdir()) == [] and not computer_id_file().exists()


def test_a_folder_with_newer_versions_says_how_to_go_on(tmp_path):
    drive, fresh = _folder(tmp_path), _folder(tmp_path, "fresh")
    _save(1, "first")
    assert _run("folder", "use", drive, "--no-encrypt")[0] == 0
    _save(2, "second in folder")
    assert _run("folder", "use-default", "--no-copy")[0] == 0
    _save(3, "second in default")
    code, text = _run("folder", "use", drive, "--no-encrypt")
    assert code == 1
    assert text.endswith(
        "Nothing was copied and nothing was switched. To save to a synced folder again, choose a "
        "different folder. The versions in this one stay readable with --from."
    )
    code, text = _run("folder", "use", fresh, "--no-encrypt")
    assert code == 0, text
    assert "Copied 2 version(s)." in text
    old_subfolder = drive / computer_id_file().read_text().strip()
    code, text = _run("history", "--from", old_subfolder)
    assert code == 0 and "second in folder" in text and "second in default" not in text


def test_another_computers_subfolder_is_refused_and_the_parent_is_named(tmp_path):
    drive = _folder(tmp_path)
    other = drive / "laptop-aaaaaa"
    save_versions(other, tmp_path / "other-claude", ["one"])
    _save(1, "first")
    before = read_tree(other)
    code, text = _run("folder", "use", other, "--no-encrypt")
    assert code == 1
    assert text == (
        f"{other} looks like the history of one computer, not a folder to keep histories in. "
        f"You probably meant its parent folder, {drive}. Nothing was changed."
    )
    assert read_tree(other) == before and _local_path() == str(history_dir())


def test_a_computers_subfolder_typed_in_other_letter_case_is_refused(tmp_path):
    drive = _folder(tmp_path)
    other = drive / "laptop-aaaaaa"
    save_versions(other, tmp_path / "other-claude", ["one"])
    _save(1, "first")
    typed = drive / "LAPTOP-AAAAAA"
    if not typed.exists():
        pytest.skip("needs a disk that ignores letter case")
    before = read_tree(other)
    code, text = _run("folder", "use", typed, "--no-encrypt")
    assert code == 1 and "looks like the history of one computer" in text and text.endswith("Nothing was changed.")
    assert read_tree(other) == before and _local_path() == str(history_dir())


def test_another_computers_subfolder_with_no_version_yet_is_refused(tmp_path):
    drive = _folder(tmp_path)
    save_versions(drive / "laptop-aaaaaa", tmp_path / "other-claude", ["one"])
    not_saved_yet = drive / "desktop-bbbbbb"
    not_saved_yet.mkdir()
    _save(1, "first")
    code, text = _run("folder", "use", not_saved_yet, "--no-encrypt")
    assert code == 1
    assert text == (
        f"{not_saved_yet} looks like the history of one computer, not a folder to keep "
        f"histories in. You probably meant its parent folder, {drive}. Nothing was changed."
    )
    assert list(not_saved_yet.iterdir()) == []


def test_a_folder_of_the_users_own_that_looks_like_an_id_can_be_chosen(tmp_path):
    mine = _folder(tmp_path, "backup-c0ffee")
    _save(1, "first")
    code, text = _run("folder", "use", mine, "--no-encrypt")
    assert code == 0, text


def test_a_history_made_by_init_at_the_top_of_a_folder_can_still_be_chosen(tmp_path):
    june = _folder(tmp_path, "June backups")
    save_versions(june, tmp_path / "june-claude", ["june"])
    _save(1, "first")
    code, text = _run("folder", "use", june, "--no-encrypt")
    assert code == 0, text


def test_a_switch_while_an_auto_save_runs_is_refused(tmp_path):
    drive = _folder(tmp_path)
    _save(1, "first")
    cfg_before = config_file().read_bytes()
    autosave_lock_file().write_text("12345\n")
    code, text = _run("folder", "use", drive, "--no-encrypt")
    assert code == 1 and text == SWITCH_BUSY_MESSAGE
    assert config_file().read_bytes() == cfg_before and list(drive.iterdir()) == []
    assert _run("folder", "use-default", "--encrypt")[1] == SWITCH_BUSY_MESSAGE
    autosave_lock_file().unlink()
    assert _run("folder", "use", drive, "--no-encrypt")[0] == 0
    assert not autosave_lock_file().exists()


def test_a_copy_stopped_halfway_leaves_the_config_and_a_second_run_completes(tmp_path, monkeypatch):
    drive = _folder(tmp_path)
    for value in (1, 2, 3):
        _save(value, f"version {value}")
    ComputerIdStore(computer_id_file()).load_or_create()
    cfg_before = config_file().read_bytes()
    real_copy_one = HistoryCopyManager._copy_one
    calls = []

    def copy_then_stop(self, entry):
        calls.append(entry.snapshot_id)
        if len(calls) == 2:
            raise RuntimeError("the computer went to sleep")
        return real_copy_one(self, entry)

    monkeypatch.setattr(history_copy.HistoryCopyManager, "_copy_one", copy_then_stop)
    code, _ = _run("folder", "use", drive, "--no-encrypt")
    assert code == 1 and config_file().read_bytes() == cfg_before
    subfolder = drive / computer_id_file().read_text().strip()
    assert list(drive.iterdir()) == [], "the copy this run made is removed with its new subfolder"
    monkeypatch.setattr(history_copy.HistoryCopyManager, "_copy_one", real_copy_one)
    code, text = _run("folder", "use", drive, "--no-encrypt")
    assert code == 0, text
    assert "Copied 3 version(s)." in text
    assert _local_path() == str(subfolder)


def test_a_truncated_encrypted_copy_already_in_the_target_is_called_damaged(tmp_path):
    drive = _folder(tmp_path)
    _save(1, "first")
    assert _run("folder", "use", drive, "--encrypt")[0] == 0
    assert _run("folder", "use-default")[0] == 0
    copy = next((drive / computer_id_file().read_text().strip() / "snapshots").iterdir())
    copy.write_bytes(copy.read_bytes()[:30])
    code, text = _run("folder", "use", drive, "--encrypt")
    assert code == 1
    assert text == (
        "Version 1 is already in the target, but that file is damaged or not the same as this "
        "computer's version 1. Nothing was switched."
    )
