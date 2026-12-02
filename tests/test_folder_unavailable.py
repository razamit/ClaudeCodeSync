"""G1: a chosen history folder that is not there at save time (sync app not
running, disk unplugged) is never created, nothing is written, the start hook
says so once a day in one line, and the end hook stays silent. Going back
to the default folder then needs ``--no-copy``, and the error says so."""

import json
import shutil

import pytest
from typer.testing import CliRunner

from claude_cfg.autosave_manager import REASON_LIMIT, AutoSaveOutcome
from claude_cfg.autosave_setup import build_autosave_manager
from claude_cfg.cli import app, output, session_hook_commands
from claude_cfg.daily_notice import DailyNoticeGate
from claude_cfg.display_text import shortened
from claude_cfg.paths import claude_dir, computer_id_file, config_file, folder_notice_file, history_dir
from claude_cfg.program_name import PROGRAM_NAME_ENV
from claude_cfg.session_hook_lines import folder_unavailable_line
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
    monkeypatch.setattr(output.console, "width", 300)


@pytest.fixture
def chosen(isolated_home, tmp_path):
    """A computer saving to a chosen folder, which then goes missing."""
    drive = tmp_path / "Google Drive" / "Claude"
    drive.mkdir(parents=True)
    write_files(claude_dir(), {"settings.json": '{"v": 1}'})
    assert runner.invoke(app, ["save", "first"]).exit_code == 0
    assert runner.invoke(app, ["folder", "use", str(drive), "--no-encrypt"]).exit_code == 0
    write_files(claude_dir(), {"settings.json": '{"v": 2}'})
    return drive


def _start() -> str:
    return runner.invoke(app, ["session-hook", "start"]).output


def _unplug(drive) -> None:
    shutil.rmtree(drive.parent)


def _expected_reason(drive) -> str:
    """The reason names the folder in full, cut only where every reason is
    cut, so a long temporary path does not change what is checked."""
    return shortened(f"the history folder {drive} is not available", REASON_LIMIT)


def test_autosave_writes_nothing_and_creates_nothing(chosen):
    _unplug(chosen)
    result = build_autosave_manager(set_up_default_history()).run()
    assert result.outcome is AutoSaveOutcome.FOLDER_UNAVAILABLE
    assert result.reason == _expected_reason(chosen)
    assert not chosen.parent.exists()


def test_missing_computer_subfolder_is_not_recreated(chosen):
    subfolder = chosen / computer_id_file().read_text().strip()
    shutil.rmtree(subfolder)
    result = build_autosave_manager(set_up_default_history()).run()
    assert result.outcome is AutoSaveOutcome.FOLDER_UNAVAILABLE
    assert not subfolder.exists() and list(chosen.iterdir()) == []


def test_start_says_it_once_a_day_in_one_line(chosen):
    _unplug(chosen)
    first = _start()
    message = json.loads(first)["systemMessage"]
    assert len(message.splitlines()) == 1
    assert message == folder_unavailable_line(_expected_reason(chosen))
    assert "nothing was saved" in message
    assert _start() == ""
    assert not chosen.parent.exists()


def test_the_notice_comes_back_the_next_day(tmp_path):
    days = iter(["2026-11-29", "2026-11-29", "2026-11-30"])
    gate = DailyNoticeGate(tmp_path / "notice.json", today=lambda: next(days))
    assert [gate.allow("folder"), gate.allow("folder"), gate.allow("folder")] == [True, False, True]


def test_end_is_silent_and_writes_nothing(chosen, isolated_home):
    _unplug(chosen)
    result = runner.invoke(app, ["session-hook", "end"])
    assert result.exit_code == 0 and result.output == ""
    assert not chosen.parent.exists()
    assert not folder_notice_file().exists()


def test_start_names_the_setup_skill_inside_the_plugin(chosen, monkeypatch):
    _unplug(chosen)
    monkeypatch.setenv(PROGRAM_NAME_ENV, "config-history")
    message = json.loads(_start())["systemMessage"]
    assert message == folder_unavailable_line(_expected_reason(chosen))
    assert message.startswith("config-history:")
    # The folder's own path may hold any text, so only the words around it are checked.
    words = message.replace(_expected_reason(chosen), "")
    assert "/config-history:setup" in words
    assert "claude-cfg" not in words and "folder use" not in words


def test_folder_back_saves_again(chosen):
    before = read_tree(chosen)
    message = json.loads(_start())["systemMessage"]
    assert "saved version 2" in message
    assert read_tree(chosen) != before


def test_manual_save_to_a_missing_folder_is_a_clear_error(chosen):
    _unplug(chosen)
    result = runner.invoke(app, ["save", "by hand"])
    assert result.exit_code == 1
    assert "not available" in result.output
    assert not chosen.parent.exists()


def _computer_folder(drive):
    return drive / computer_id_file().read_text().strip()


@pytest.mark.parametrize("lose", ["whole folder", "computer subfolder"])
def test_going_back_to_the_default_names_no_copy_when_the_folder_is_missing(chosen, lose):
    missing = chosen.parent if lose == "whole folder" else _computer_folder(chosen)
    shutil.rmtree(missing)
    config_before = config_file().read_bytes()
    result = runner.invoke(app, ["folder", "use-default"])
    assert result.exit_code == 1
    text = " ".join(result.output.split())
    assert str(chosen) in text and "--no-copy" in text and "Nothing was changed" in text
    assert config_file().read_bytes() == config_before
    assert not missing.exists()


def test_no_copy_goes_back_to_the_default_and_says_where_the_versions_are(chosen):
    subfolder = _computer_folder(chosen)
    _unplug(chosen)
    result = runner.invoke(app, ["folder", "use-default", "--no-copy"])
    assert result.exit_code == 0, result.output
    text = " ".join(result.output.split())
    assert f"Back to the default history folder: {history_dir()}" in text
    assert f"The versions in {subfolder} were not copied" in text
    assert "Nothing was copied: the versions on that backend" not in text
    assert "Automatic saving is on." in text
    cfg = json.loads(config_file().read_text())
    assert cfg["local"] == {"path": str(history_dir())} and "history_folder" not in cfg
    assert not chosen.parent.exists()


def test_after_no_copy_the_next_save_goes_to_the_default_folder(chosen):
    _unplug(chosen)
    assert runner.invoke(app, ["folder", "use-default", "--no-copy"]).exit_code == 0
    before = sorted(p.name for p in (history_dir() / "snapshots").iterdir())
    message = json.loads(_start())["systemMessage"]
    assert "saved version" in message
    after = sorted(p.name for p in (history_dir() / "snapshots").iterdir())
    assert len(after) == len(before) + 1
    assert not chosen.parent.exists()


def test_no_copy_with_the_folder_present_copies_nothing(chosen):
    before = read_tree(chosen)
    default_before = read_tree(history_dir())
    result = runner.invoke(app, ["folder", "use-default", "--no-copy"])
    assert result.exit_code == 0, result.output
    assert "were not copied" in " ".join(result.output.split())
    assert read_tree(chosen) == before and read_tree(history_dir()) == default_before


def test_hook_time_limits_are_unchanged():
    limits = session_hook_commands.TIME_LIMITS
    assert (limits.remote_seconds, limits.start_autosave_seconds, limits.end_autosave_seconds) == (3.0, 6.0, 20.0)
