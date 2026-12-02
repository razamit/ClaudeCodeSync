"""The session hooks before setup (decision row 34): they save nothing,
prune nothing and write no config. Session start shows one line, at most
once a day, through ``systemMessage``; session end shows nothing."""

import json

import pytest
from typer.testing import CliRunner

from claude_cfg.cli import app
from claude_cfg.daily_notice import DailyNoticeGate
from claude_cfg.paths import claude_dir, config_file, folder_notice_file, history_dir, state_file
from claude_cfg.program_name import PROGRAM_NAME_ENV
from claude_cfg.session_hook_manager import (
    NOT_SET_UP_NOTICE_KIND,
    SessionHookActions,
    SessionHookManager,
)
from tests.setup_helpers import set_up_default_history
from tests.sync_helpers import write_files

runner = CliRunner()
PLUGIN_LINE = (
    "config-history is installed but not set up, so nothing is saved. "
    "Type /config-history:setup to choose where to save your history."
)
CLI_LINE = (
    "claude-cfg is installed but not set up, so nothing is saved. To set it up, run "
    "`claude-cfg folder use-default` to save it in this tool's own folder, "
    "`claude-cfg folder use <folder>` to save it in a folder you choose, or "
    "`claude-cfg init` to set up a sync backend."
)


@pytest.fixture(autouse=True)
def some_settings(isolated_home):
    write_files(claude_dir(), {"settings.json": '{"model": "opus"}', "CLAUDE.md": "# rules"})


def _hook(event: str) -> str:
    result = runner.invoke(app, ["session-hook", event])
    assert result.exit_code == 0
    return result.output


def _nothing_saved() -> None:
    assert not config_file().exists()
    assert not history_dir().exists()
    assert not state_file().exists()


@pytest.mark.parametrize("plugin, expected", [(True, PLUGIN_LINE), (False, CLI_LINE)])
def test_start_shows_one_line_and_saves_nothing(monkeypatch, plugin, expected):
    if plugin:
        monkeypatch.setenv(PROGRAM_NAME_ENV, "config-history")
    output = _hook("start")
    lines = output.splitlines()
    assert len(lines) == 1
    document = json.loads(lines[0])
    assert list(document) == ["systemMessage"]
    assert document["systemMessage"] == expected
    assert "\n" not in document["systemMessage"]
    _nothing_saved()


def test_start_shows_the_line_once_a_day():
    assert _hook("start") != ""
    assert _hook("start") == ""
    assert _hook("start") == ""
    _nothing_saved()
    assert NOT_SET_UP_NOTICE_KIND in json.loads(folder_notice_file().read_text())


def test_end_shows_nothing_and_saves_nothing():
    assert _hook("end") == ""
    _nothing_saved()
    assert not folder_notice_file().exists()


def test_after_setup_the_start_hook_saves_again():
    assert "not set up" in _hook("start")
    set_up_default_history()
    message = json.loads(_hook("start"))["systemMessage"]
    assert message.startswith("claude-cfg: saved version 1")


class _MustNotRun:
    """Fails the test if the hook saves, prunes or checks anything before setup."""

    def __init__(self) -> None:
        self.calls = []

    def __call__(self, *arguments):
        self.calls.append(arguments)
        raise AssertionError("called before setup")


def _manager_without_config(tmp_path, days):
    must_not_run = _MustNotRun()
    actions = SessionHookActions(
        load_config=lambda: None,
        run_autosave=must_not_run,
        detect_changes=must_not_run,
        check_remote=must_not_run,
        settings_copied=must_not_run,
    )
    gate = DailyNoticeGate(tmp_path / "notice.json", today=lambda: next(days))
    return SessionHookManager(actions, notice_gate=gate), must_not_run


def test_the_manager_runs_nothing_and_shows_the_line_again_the_next_day(tmp_path):
    days = iter(["2026-12-02", "2026-12-02", "2026-12-03"])
    manager, must_not_run = _manager_without_config(tmp_path, days)
    first, second, next_day = (manager.start_notice_json() for _ in range(3))
    assert json.loads(first)["systemMessage"] == CLI_LINE
    assert second is None
    assert json.loads(next_day)["systemMessage"] == CLI_LINE
    manager.run_end()
    assert must_not_run.calls == []


def test_the_not_set_up_notice_has_its_own_day_record(tmp_path):
    """The once-a-day record of another notice does not hide this one."""
    gate = DailyNoticeGate(tmp_path / "notice.json", today=lambda: "2026-12-02")
    assert gate.allow("history_folder_unavailable")
    assert gate.allow(NOT_SET_UP_NOTICE_KIND)

