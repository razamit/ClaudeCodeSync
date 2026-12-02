"""Before setup nothing is saved (decision row 34): commands that need a
history refuse under both names and write nothing, and the commands a new
computer needs before setup keep working and leave no config behind."""

import json
import os
import stat
import sys

import pytest
from typer.testing import CliRunner

from claude_cfg.cli import app, output
from claude_cfg.history_key_file import write_new_key_file, read_key
from claude_cfg.paths import claude_dir, config_dir, config_file, history_dir
from claude_cfg.program_name import PROGRAM_NAME_ENV
from tests.folder_helpers import save_versions
from tests.sync_helpers import read_tree, write_files

runner = CliRunner()

# Every command that reads or writes this computer's history or its config.
NEEDS_SETUP = [
    ["save"],
    ["save", "a label"],
    ["push"],
    ["list"],
    ["history"],
    ["diff"],
    ["diff", "--point", "1"],
    ["status"],
    ["status", "--offline"],
    ["restore"],
    ["restore", "--dry-run", "--point", "1"],
    ["pull"],
    ["autosave"],
    ["config", "autosave"],
    ["config", "autosave", "--enable"],
    ["config", "autosave", "--keep", "5"],
    ["config", "show"],
    ["config", "set", "storage", "local"],
    ["config", "encrypt"],
    ["config", "track-defaults"],
    ["config", "mcp"],
    ["config", "mcp", "--enable"],
]
PLUGIN_REFUSAL = (
    "config-history is not set up yet, so nothing is saved. "
    "Type /config-history:setup to choose where to save your history."
)
CLI_REFUSAL = (
    "claude-cfg is not set up yet, so nothing is saved. To set it up, run "
    "`claude-cfg folder use-default` to save it in this tool's own folder, "
    "`claude-cfg folder use <folder>` to save it in a folder you choose, or "
    "`claude-cfg init` to set up a sync backend."
)


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 400)


@pytest.fixture
def as_plugin(monkeypatch):
    monkeypatch.setenv(PROGRAM_NAME_ENV, "config-history")


@pytest.fixture
def laptop(tmp_path):
    """Another computer's encrypted history in a drive folder, and its key file."""
    key_file = tmp_path / "copy-of-a.key"
    write_new_key_file(key_file)
    folder = tmp_path / "drive" / "laptop-aaaaaa"
    save_versions(folder, tmp_path / "a-claude", ["one", "two", "three"], read_key(key_file))
    return folder, key_file


def _invoke(*arguments):
    result = runner.invoke(app, [str(argument) for argument in arguments])
    return result.exit_code, " ".join(result.output.split())


def _nothing_written() -> None:
    assert not config_file().exists()
    assert not history_dir().exists()


@pytest.mark.parametrize("command", NEEDS_SETUP, ids=" ".join)
def test_a_command_that_needs_a_history_refuses_under_the_cli_name(command):
    write_files(claude_dir(), {"settings.json": '{"v": 1}'})
    code, text = _invoke(*command)
    assert code == 1
    assert text == CLI_REFUSAL
    _nothing_written()
    assert not config_dir().exists()


@pytest.mark.parametrize("command", NEEDS_SETUP, ids=" ".join)
def test_a_command_that_needs_a_history_refuses_under_the_plugin_name(as_plugin, command):
    write_files(claude_dir(), {"settings.json": '{"v": 1}'})
    code, text = _invoke(*command)
    assert code == 1
    assert text == PLUGIN_REFUSAL
    assert "claude-cfg" not in text and "config-history init" not in text
    _nothing_written()


def test_key_file_without_from_is_still_a_usage_error(tmp_path):
    code, _ = _invoke("restore", "--dry-run", "--key-file", tmp_path / "some.key")
    assert code == 2
    _nothing_written()


def test_folder_show_json_reports_none_and_keeps_every_key():
    result = runner.invoke(app, ["folder", "show", "--json"])
    assert result.exit_code == 0
    assert json.loads(result.output) == {
        "setup": "none",
        "storage": None,
        "history_path": None,
        "history_folder": None,
        "computer_id": None,
        "encrypted": False,
        "key_file": None,
        "key_file_present": False,
        "versions": 0,
        "available": True,
        "problem": None,
        "autosave": False,
        "copied_from_another_computer": False,
    }
    _nothing_written()


@pytest.mark.parametrize("plugin, expected", [
    (False, CLI_REFUSAL),
    (True, PLUGIN_REFUSAL),
])
def test_folder_show_says_it_is_not_set_up_and_how(monkeypatch, plugin, expected):
    if plugin:
        monkeypatch.setenv(PROGRAM_NAME_ENV, "config-history")
    result = runner.invoke(app, ["folder", "show"])
    assert result.exit_code == 0
    assert len(result.output.strip().splitlines()) == 2
    assert " ".join(result.output.split()) == expected
    _nothing_written()


def test_folder_scan_works_and_writes_nothing(laptop):
    folder, _ = laptop
    code, text = _invoke("folder", "scan", folder.parent)
    assert code == 0 and "laptop-aaaaaa" in text and "3 versions" in text
    _nothing_written()


@pytest.mark.parametrize("command", [["history"], ["diff"], ["diff", "--point", "2"]], ids=" ".join)
def test_reading_another_history_works_before_setup(laptop, command):
    folder, key_file = laptop
    write_files(claude_dir(), {"settings.json": '{"mine": true}'})
    code, text = _invoke(*command, "--from", folder, "--key-file", key_file)
    assert code == 0, text
    assert "Reading another history" in text
    _nothing_written()


def test_restore_from_a_folder_dry_run_works_and_writes_nothing(laptop):
    folder, key_file = laptop
    write_files(claude_dir(), {"settings.json": '{"mine": true}'})
    before_claude, before_folder = read_tree(claude_dir()), read_tree(folder)
    code, text = _invoke("restore", "--dry-run", "--from", folder, "--point", "2", "--key-file", key_file)
    assert code == 0 and "Dry run: nothing was written." in text, text
    assert read_tree(claude_dir()) == before_claude and read_tree(folder) == before_folder
    _nothing_written()
    assert not config_dir().exists()


@pytest.mark.parametrize("plugin, hint", [
    (False, "`claude-cfg folder use-default`"),
    (True, "Type /config-history:setup"),
])
def test_restore_from_a_folder_and_its_undo_work_and_leave_no_config(monkeypatch, laptop, plugin, hint):
    if plugin:
        monkeypatch.setenv(PROGRAM_NAME_ENV, "config-history")
    folder, key_file = laptop
    write_files(claude_dir(), {"settings.json": '{"mine": true}'})
    code, text = _invoke("restore", "--from", folder, "--point", "2", "--key-file", key_file)
    assert code == 0, text
    assert json.loads((claude_dir() / "settings.json").read_text()) == {"version": 2}
    assert "is not set up yet, so nothing is saved" in text and hint in text
    assert "the next save records" not in text
    _nothing_written()
    code, text = _invoke("undo")
    assert code == 0, text
    assert "Undid the restore of version 2" in text, "the words of the local history, as the restore used"
    assert json.loads((claude_dir() / "settings.json").read_text()) == {"mine": True}
    _nothing_written()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes; Windows ACLs are per user already")
def test_a_restore_as_the_first_command_makes_the_tool_folder_owner_only(laptop):
    """Decision row 35 point 4: the backup of a restore before setup is the
    first thing written to the tool's folder, which is made owner-only."""
    folder, key_file = laptop
    write_files(claude_dir(), {"settings.json": '{"mine": true}'})
    assert not config_dir().exists()
    code, text = _invoke("restore", "--from", folder, "--point", "2", "--key-file", key_file)
    assert code == 0, text
    for made in [config_dir()] + [path for path in config_dir().rglob("*") if path.is_dir()]:
        assert stat.S_IMODE(os.stat(made).st_mode) == 0o700, made


def test_from_the_default_folder_path_is_another_history_before_setup(tmp_path):
    """With no config, ``~/.claude-cfg/history`` is not this computer's
    history, so ``--from`` it reads it as another one, never written to."""
    save_versions(history_dir(), tmp_path / "old-claude", ["left from an old install"])
    before = read_tree(history_dir())
    code, text = _invoke("history", "--from", history_dir())
    assert code == 0 and "Reading another history" in text and "left from an old install" in text
    assert read_tree(history_dir()) == before and not config_file().exists()


def test_init_works_before_setup_and_writes_its_own_config(tmp_path):
    answers = ["local", str(tmp_path / "chosen"), "n", "n", "n"]
    result = runner.invoke(app, ["init"], input="\n".join(answers) + "\n")
    assert result.exit_code == 0, result.output
    saved = json.loads(config_file().read_text())
    assert saved["storage"] == "local" and saved["local"]["path"] == str(tmp_path / "chosen")
    assert "automatic_default" not in saved
