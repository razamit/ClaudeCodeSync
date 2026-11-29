"""G1: a chosen history folder that is not there at save time (sync app not
running, disk unplugged) is never created, nothing is written, the start hook
says so once a day in one line, and the end hook stays silent."""

import json
import shutil

import pytest
from typer.testing import CliRunner

from claude_cfg.autosave_manager import AutoSaveOutcome
from claude_cfg.autosave_setup import build_autosave_manager
from claude_cfg.cli import app, output, session_hook_commands
from claude_cfg.daily_notice import DailyNoticeGate
from claude_cfg.default_history import load_or_create_config
from claude_cfg.paths import claude_dir, computer_id_file, folder_notice_file
from claude_cfg.program_name import PROGRAM_NAME_ENV
from tests.sync_helpers import read_tree, write_files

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


def test_autosave_writes_nothing_and_creates_nothing(chosen):
    _unplug(chosen)
    result = build_autosave_manager(load_or_create_config()).run()
    assert result.outcome is AutoSaveOutcome.FOLDER_UNAVAILABLE
    assert str(chosen) in result.reason
    assert not chosen.parent.exists()


def test_missing_computer_subfolder_is_not_recreated(chosen):
    subfolder = chosen / computer_id_file().read_text().strip()
    shutil.rmtree(subfolder)
    result = build_autosave_manager(load_or_create_config()).run()
    assert result.outcome is AutoSaveOutcome.FOLDER_UNAVAILABLE
    assert not subfolder.exists() and list(chosen.iterdir()) == []


def test_start_says_it_once_a_day_in_one_line(chosen):
    _unplug(chosen)
    first = _start()
    message = json.loads(first)["systemMessage"]
    assert len(message.splitlines()) == 1
    assert str(chosen) in message and "nothing was saved" in message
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
    assert message.startswith("config-history:")
    assert "/config-history:setup" in message
    assert "claude-cfg" not in message and "folder use" not in message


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


def test_hook_time_limits_are_unchanged():
    limits = session_hook_commands.TIME_LIMITS
    assert (limits.remote_seconds, limits.start_autosave_seconds, limits.end_autosave_seconds) == (3.0, 6.0, 20.0)
