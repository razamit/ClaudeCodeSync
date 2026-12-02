"""Behaviour of the folder switch that works and must keep working.

Each test here pins one rule a change could switch off without another
test failing: what the check of versions only the target holds passes over
and when it refuses, the "never trapped" rule for a switch without
encryption (decision row 30 point 3), and the rules that tell a computer's
subfolder from a folder of the user's own.
"""

import json

import pytest
from typer.testing import CliRunner

from claude_cfg.cli import app, output
from claude_cfg.history_folder import is_computer_subfolder
from claude_cfg.paths import claude_dir, computer_id_file, config_file, history_dir, history_key_file
from claude_cfg.target_version_check import unreadable_after_switch_message
from tests.folder_helpers import save_versions
from tests.setup_helpers import set_up_default_history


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
    claude_dir().mkdir(parents=True, exist_ok=True)
    (claude_dir() / "settings.json").write_text(json.dumps({"v": value}))
    code, text = _run("save", message)
    assert code == 0, text


def _subfolder(drive):
    return drive / computer_id_file().read_text().strip()


def _remove_version(history, number):
    for path in (history / "snapshots").iterdir():
        if path.name.startswith(f"{number:03d}_"):
            path.unlink()


def _local_path():
    return json.loads(config_file().read_text())["local"]["path"]


def _version_one_only_in_the_default_folder(tmp_path, *drive_options):
    """Version 1 stays in the default folder only, as after retention
    pruned it from the chosen folder; version 2 is in the chosen folder."""
    drive = _folder(tmp_path)
    assert _run("folder", "use", drive, *drive_options)[0] == 0
    _save(2, "second")
    _remove_version(_subfolder(drive), 1)
    return drive


def test_a_cut_short_encrypted_version_only_the_target_holds_is_passed_over(tmp_path):
    assert _run("folder", "use-default", "--encrypt")[0] == 0
    _save(1, "first")
    _version_one_only_in_the_default_folder(tmp_path, "--encrypt")
    for path in (history_dir() / "snapshots").iterdir():
        path.write_bytes(path.read_bytes()[:30])
    code, text = _run("folder", "use-default", "--encrypt")
    assert code == 0, text


def test_a_plain_version_only_the_target_holds_does_not_refuse_a_new_key(tmp_path):
    _save(1, "first")
    _version_one_only_in_the_default_folder(tmp_path, "--no-encrypt")
    code, text = _run("folder", "use-default", "--encrypt")
    assert code == 0, text
    assert _local_path() == str(history_dir())


def test_a_half_length_version_only_the_target_holds_names_damage_as_a_cause(tmp_path):
    assert _run("folder", "use-default", "--encrypt")[0] == 0
    _save(1, "first")
    _save(2, "second")
    drive = _folder(tmp_path)
    assert _run("folder", "use", drive, "--encrypt")[0] == 0
    _remove_version(_subfolder(drive), 1)
    for path in (history_dir() / "snapshots").iterdir():
        if path.name.startswith("001_"):
            whole = path.read_bytes()
            path.write_bytes(whole[: len(whole) // 2])
    code, text = _run("folder", "use-default", "--encrypt")
    assert code == 1
    assert text == unreadable_after_switch_message(1) == (
        "Version 1 already in the target is encrypted with another key or a passphrase, or its file "
        "is damaged or not fully downloaded, so this switch would leave it unreadable. Nothing was switched."
    )


def test_without_encryption_a_version_only_the_target_holds_that_no_key_opens_never_refuses(tmp_path):
    """Decision row 30 point 3: a switch without encryption is never refused
    for that reason, so going back is never trapped."""
    assert _run("folder", "use-default", "--encrypt")[0] == 0
    _save(1, "first")
    _version_one_only_in_the_default_folder(tmp_path, "--no-encrypt")
    history_key_file().unlink()
    code, text = _run("folder", "use-default", "--no-encrypt")
    assert code == 0, text
    assert _local_path() == str(history_dir())


def test_an_id_shaped_sibling_must_hold_a_history_for_the_sibling_rule_to_refuse(tmp_path):
    drive = _folder(tmp_path)
    (drive / "laptop-aaaaaa").mkdir()
    mine = drive / "desktop-bbbbbb"
    mine.mkdir()
    _save(1, "first")
    code, text = _run("folder", "use", mine, "--no-encrypt")
    assert code == 0, text
    assert _local_path().startswith(str(mine))


def test_the_name_comparison_ignores_letter_case_on_any_disk(tmp_path):
    """The case test in test_folder_switch_refusals.py needs a disk that
    ignores case; this one checks the comparison itself."""
    drive = _folder(tmp_path)
    save_versions(drive / "LAPTOP-AAAAAA", tmp_path / "src", ["one"])
    assert is_computer_subfolder(drive / "LAPTOP-AAAAAA")
    not_saved_yet = drive / "Desktop-BBBBBB"
    not_saved_yet.mkdir()
    assert is_computer_subfolder(not_saved_yet)
    alone = _folder(tmp_path, "elsewhere") / "BACKUP-C0FFEE"
    alone.mkdir()
    assert not is_computer_subfolder(alone)
