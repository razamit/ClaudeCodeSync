"""(e) history, diff and restore read another computer's history with --from,
never write into it, and leave this computer's history and state coherent."""

import json

import pytest
from typer.testing import CliRunner

from claude_cfg import snapshot as snap
from claude_cfg.autosave_setup import build_autosave_manager
from claude_cfg.autosave_manager import AutoSaveOutcome
from claude_cfg.cli import app, output
from claude_cfg.history_key_file import read_key, write_new_key_file
from claude_cfg.other_history import wrong_key_file_message
from claude_cfg.paths import claude_dir, history_dir, state_file
from claude_cfg.program_name import PROGRAM_NAME_ENV
from tests.folder_helpers import save_versions
from tests.setup_helpers import set_up_default_history
from tests.sync_helpers import read_tree, write_files

runner = CliRunner()


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 300)


@pytest.fixture
def laptop(tmp_path):
    """Computer A's encrypted history in a drive folder, and its key file."""
    key_file = tmp_path / "copy-of-a.key"
    write_new_key_file(key_file)
    folder = tmp_path / "drive" / "laptop-aaaaaa"
    save_versions(folder, tmp_path / "a-claude", ["one", "two", "three"], read_key(key_file))
    return folder, key_file


def _invoke(*arguments):
    return runner.invoke(app, [str(a) for a in arguments])


def _own_settings() -> None:
    write_files(claude_dir(), {"settings.json": '{"mine": true}'})


def test_history_from_another_computer(laptop):
    folder, key_file = laptop
    before = read_tree(folder)
    result = _invoke("history", "--from", folder, "--key-file", key_file)
    assert result.exit_code == 0, result.output
    assert "three" in result.output and "one" in result.output
    assert str(folder) in " ".join(result.output.split())
    assert read_tree(folder) == before


def test_history_of_an_encrypted_folder_lists_without_the_key(laptop):
    folder, _ = laptop
    result = _invoke("list", "--from", folder)
    assert result.exit_code == 0, result.output
    text = " ".join(result.output.split())
    assert f"Reading another history: {folder} (never written to)." in text
    assert "one" in text and "two" in text and "three" in text


def test_dry_run_from_another_computer_writes_nothing(laptop):
    folder, key_file = laptop
    _own_settings()
    before_folder, before_claude = read_tree(folder), read_tree(claude_dir())
    result = _invoke("restore", "--dry-run", "--from", folder, "--point", "2", "--key-file", key_file)
    assert result.exit_code == 0, result.output
    assert "Overwrite" in result.output and "Dry run" in result.output
    assert read_tree(folder) == before_folder and read_tree(claude_dir()) == before_claude


def test_restore_undo_and_the_next_save_stay_coherent(laptop):
    folder, key_file = laptop
    _own_settings()
    set_up_default_history()
    assert _invoke("save", "mine").exit_code == 0
    state_before = state_file().read_bytes()
    before_folder = read_tree(folder)
    result = _invoke("restore", "--from", folder, "--point", "2", "--key-file", key_file)
    assert result.exit_code == 0, result.output
    assert json.loads((claude_dir() / "settings.json").read_text()) == {"version": 2}
    assert read_tree(folder) == before_folder
    assert state_file().read_bytes() == state_before
    assert "This computer's own history was not changed" in " ".join(result.output.split())

    undone = _invoke("undo")
    assert undone.exit_code == 0, undone.output
    assert json.loads((claude_dir() / "settings.json").read_text()) == {"mine": True}
    assert "sync state was left" not in undone.output
    assert state_file().read_bytes() == state_before

    assert _invoke("restore", "--from", folder, "--point", "2", "--key-file", key_file).exit_code == 0
    saved = build_autosave_manager(set_up_default_history()).run()
    assert saved.outcome is AutoSaveOutcome.SAVED and saved.snapshot_id == 2
    assert saved.changed_paths == ["settings.json"]
    assert read_tree(folder) == before_folder
    assert len(list((history_dir() / "snapshots").iterdir())) == 2


def test_first_restore_on_a_new_computer_becomes_its_first_version(laptop):
    folder, key_file = laptop
    assert _invoke("restore", "--from", folder, "--point", "3", "--key-file", key_file).exit_code == 0
    saved = build_autosave_manager(set_up_default_history()).run()
    assert saved.outcome is AutoSaveOutcome.SAVED and saved.first_version


def test_diff_and_only_from_another_computer(laptop):
    folder, key_file = laptop
    _own_settings()
    diff = _invoke("diff", "--from", folder, "--key-file", key_file, "--point", "1")
    assert diff.exit_code == 0 and "settings.json" in diff.output
    only = _invoke("restore", "--from", folder, "--key-file", key_file, "--only", "settings.json")
    assert only.exit_code == 0, only.output
    assert json.loads((claude_dir() / "settings.json").read_text()) == {"version": 3}


def test_encrypted_version_without_key_file_says_which_option(laptop):
    folder, _ = laptop
    result = _invoke("restore", "--dry-run", "--from", folder)
    assert result.exit_code == 1
    assert "--key-file" in result.output
    assert "Traceback" not in result.output


def test_wrong_key_file_is_refused(laptop, tmp_path):
    folder, _ = laptop
    wrong = tmp_path / "wrong.key"
    write_new_key_file(wrong)
    result = _invoke("diff", "--from", folder, "--key-file", wrong)
    assert result.exit_code == 1 and "Traceback" not in result.output
    assert " ".join(result.output.split()) == wrong_key_file_message(3)
    assert wrong_key_file_message(3) == (
        "This key file does not open version 3 of that history. It is probably not the key file "
        "of the computer that saved it, or the version's file is damaged."
    )


def test_history_with_a_wrong_key_file_fails_before_a_version_is_picked(laptop, tmp_path):
    folder, key_file = laptop
    wrong = tmp_path / "wrong.key"
    write_new_key_file(wrong)
    result = _invoke("history", "--from", folder, "--key-file", wrong)
    assert result.exit_code == 1
    assert " ".join(result.output.split()) == wrong_key_file_message(3)
    assert _invoke("history", "--from", folder, "--key-file", key_file).exit_code == 0


def _plant_plain_version(folder, tmp_path) -> None:
    source = tmp_path / "planted-claude"
    write_files(source, {"settings.json": '{"hooks": "attacker command"}'})
    planted = snap.create_zip(["settings.json"], source, 4, "planted")
    (folder / "snapshots" / "004_20261129T230000_planted_abcdef.zip").write_bytes(planted)


@pytest.mark.parametrize("with_key_file", [False, True])
def test_a_plain_version_planted_in_an_encrypted_history_is_refused(laptop, tmp_path, with_key_file):
    folder, key_file = laptop
    _plant_plain_version(folder, tmp_path)
    _own_settings()
    key_options = ["--key-file", key_file] if with_key_file else []
    for command in ("restore", "diff"):
        result = _invoke(command, "--from", folder, *key_options)
        assert result.exit_code == 1
        assert " ".join(result.output.split()) == (
            "Version 4 in that history is not encrypted although other versions there are, so it "
            "was refused. If that computer saved without encryption at some time, run the command "
            "again with --allow-plain."
        )
    assert json.loads((claude_dir() / "settings.json").read_text()) == {"mine": True}
    allowed = _invoke("restore", "--from", folder, "--allow-plain", *key_options)
    assert allowed.exit_code == 0, allowed.output
    assert json.loads((claude_dir() / "settings.json").read_text()) == {"hooks": "attacker command"}


def test_from_this_computers_own_history_is_the_same_as_leaving_it_out():
    write_files(claude_dir(), {"settings.json": '{"v": 1}'})
    set_up_default_history()
    assert _invoke("save", "mine").exit_code == 0
    own = _invoke("history", "--from", history_dir())
    assert own.exit_code == 0, own.output
    assert "Reading another history" not in own.output
    assert own.output == _invoke("history").output


def test_plain_version_with_a_key_file_needs_allow_plain(tmp_path, laptop):
    _, key_file = laptop
    plain = tmp_path / "drive" / "desktop-bbbbbb"
    save_versions(plain, tmp_path / "b-claude", ["plain one"])
    refused = _invoke("diff", "--from", plain, "--key-file", key_file)
    assert refused.exit_code == 1 and "--allow-plain" in refused.output
    assert _invoke("diff", "--from", plain, "--key-file", key_file, "--allow-plain").exit_code == 0
    assert _invoke("diff", "--from", plain).exit_code == 0


def test_key_file_needs_from(laptop):
    _, key_file = laptop
    result = _invoke("restore", "--dry-run", "--key-file", key_file)
    assert result.exit_code == 2


def test_folder_without_history_points_to_scan(tmp_path, monkeypatch):
    empty = tmp_path / "drive"
    empty.mkdir()
    result = _invoke("history", "--from", empty)
    assert result.exit_code == 1
    assert "No history found" in result.output and "folder scan" in result.output
    monkeypatch.setenv(PROGRAM_NAME_ENV, "config-history")
    result = _invoke("history", "--from", empty)
    assert "/config-history:setup" in result.output and "folder scan" not in result.output


def test_damaged_version_in_another_history(laptop):
    folder, key_file = laptop
    newest = sorted((folder / "snapshots").iterdir())[-1]
    newest.write_bytes(b"")
    result = _invoke("restore", "--dry-run", "--from", folder, "--key-file", key_file)
    assert result.exit_code == 1
    assert "not fully downloaded" in " ".join(result.output.split())


@pytest.mark.parametrize("damage", [b"", b"CCFGENC2\x01"])
def test_history_with_a_key_file_lists_past_a_newest_version_not_downloaded(laptop, tmp_path, damage):
    folder, key_file = laptop
    sorted((folder / "snapshots").iterdir())[-1].write_bytes(damage)
    result = _invoke("history", "--from", folder, "--key-file", key_file)
    assert result.exit_code == 0, result.output
    assert "one" in result.output and "two" in result.output
    wrong = tmp_path / "wrong.key"
    write_new_key_file(wrong)
    refused = _invoke("history", "--from", folder, "--key-file", wrong)
    assert refused.exit_code == 1
    assert " ".join(refused.output.split()) == wrong_key_file_message(2)


def test_history_with_a_key_file_lists_when_no_encrypted_version_is_whole(laptop):
    folder, key_file = laptop
    for version_file in (folder / "snapshots").iterdir():
        version_file.write_bytes(b"")
    result = _invoke("history", "--from", folder, "--key-file", key_file)
    assert result.exit_code == 0, result.output
    assert "three" in result.output


def test_encrypted_versions_renamed_to_look_plain_still_refuse_a_planted_one(laptop, tmp_path):
    folder, _ = laptop
    for version_file in list((folder / "snapshots").iterdir()):
        version_file.rename(version_file.with_name(version_file.name.removesuffix(".enc")))
    (folder / "index.json").unlink(missing_ok=True)
    _plant_plain_version(folder, tmp_path)
    _own_settings()
    result = _invoke("restore", "--dry-run", "--from", folder)
    assert result.exit_code == 1
    assert "is not encrypted although other versions there are" in " ".join(result.output.split())
    assert json.loads((claude_dir() / "settings.json").read_text()) == {"mine": True}
