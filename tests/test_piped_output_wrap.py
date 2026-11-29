"""Piped output keeps every path on one line, so Claude can read a path and
pass it back as an ``--only`` value. A terminal keeps rich's own wrapping."""

import io

import pytest
from rich.console import Console
from typer.testing import CliRunner

from claude_cfg.cli import app, output
from claude_cfg.cli.output import PipeFriendlyConsole
from claude_cfg.default_history import load_or_create_config
from claude_cfg.paths import claude_dir
from tests.sync_helpers import write_files

LONG_PATH = (
    "skills/release-notes-writer/references/"
    "how-to-write-release-notes-for-a-python-package-step-by-step.md"
)
NARROW_WIDTH = 80


@pytest.fixture(autouse=True)
def narrow_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", NARROW_WIDTH)


def invoke(*args):
    result = CliRunner().invoke(app, list(args))
    assert result.exit_code == 0, result.output
    return result.output


@pytest.fixture
def saved_long_path(isolated_home):
    write_files(claude_dir(), {"CLAUDE.md": "# one", LONG_PATH: "one"})
    load_or_create_config()
    invoke("save", "first")
    write_files(claude_dir(), {LONG_PATH: "two"})


def test_dry_run_prints_a_long_path_on_one_line(saved_long_path):
    text = invoke("restore", "--dry-run", "--point", "1")
    assert any(line.strip().endswith(LONG_PATH) for line in text.splitlines()), text


def test_status_prints_a_long_path_on_one_line(saved_long_path):
    text = invoke("status")
    assert any(line.strip().endswith(LONG_PATH) for line in text.splitlines()), text


def test_history_table_still_renders_when_piped(saved_long_path):
    invoke("save", "a much longer message " * 6)
    text = invoke("history")
    assert "Version" in text and "What changed" in text
    assert all(len(line) <= NARROW_WIDTH for line in text.splitlines()), text


def test_a_terminal_still_wraps_long_lines():
    terminal = PipeFriendlyConsole(file=io.StringIO(), force_terminal=True, width=40)
    terminal.print("word " * 20)
    assert len(terminal.file.getvalue().splitlines()) > 1


def test_soft_wrap_asked_for_explicitly_is_kept():
    piped = PipeFriendlyConsole(file=io.StringIO(), soft_wrap=True, force_terminal=True, width=40)
    piped.print("word " * 20)
    assert len(piped.file.getvalue().splitlines()) == 1
    assert isinstance(piped, Console)
