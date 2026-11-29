"""``undo`` reverts only the most recent restore; ``undo --earlier`` goes further back.

The reviewer's scenario: restore version 1 and keep it, later do a partial
restore and undo it. A second ``undo`` used to revert the kept restore of
version 1 too. Now it changes nothing, says so and names the earlier
restore and how to undo it on purpose.
"""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from claude_cfg.cli import app, output
from claude_cfg.default_history import load_or_create_config
from claude_cfg.paths import claude_dir
from claude_cfg.program_name import PROGRAM_NAME_ENV
from tests.sync_helpers import write_files

runner = CliRunner()


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 300)


@pytest.fixture
def plugin_name(monkeypatch):
    monkeypatch.setenv(PROGRAM_NAME_ENV, "config-history")


@pytest.fixture
def two_versions(isolated_home):
    """Version 1 has {"v": 1} and "# a", version 2 has {"v": 2} and "# b"."""
    write_files(claude_dir(), {"settings.json": '{"v": 1}', "CLAUDE.md": "# a"})
    load_or_create_config()
    invoke("save", "one")
    write_files(claude_dir(), {"settings.json": '{"v": 2}', "CLAUDE.md": "# b"})
    invoke("save", "two")


def invoke(*args, expected_exit=0):
    result = runner.invoke(app, list(args))
    assert result.exit_code == expected_exit, result.output
    return " ".join(result.output.split())


def settings():
    return json.loads((claude_dir() / "settings.json").read_text())


def kept_restore_then_undone_partial_restore():
    invoke("restore", "--point", "1")
    assert settings() == {"v": 1}
    invoke("restore", "--point", "2", "--only", "CLAUDE.md")
    invoke("undo")
    assert (claude_dir() / "CLAUDE.md").read_text() == "# a"


def test_second_undo_keeps_the_earlier_restore(plugin_name, two_versions):
    kept_restore_then_undone_partial_restore()
    refused = invoke("undo", expected_exit=1)
    assert settings() == {"v": 1}, "the kept restore of version 1 is left alone"
    assert "The most recent restore that changed anything, of version 2 from just now (" in refused
    assert "was already undone, so nothing was changed." in refused
    assert "An earlier restore, of version 1 from just now (" in refused
    assert "has not been undone." in refused
    assert ("Ask Claude to undo that earlier restore "
            "(it runs `config-history undo --earlier`).") in refused


def test_earlier_option_undoes_the_named_restore(plugin_name, two_versions):
    kept_restore_then_undone_partial_restore()
    undone = invoke("undo", "--earlier")
    assert settings() == {"v": 2}
    assert "Undid the restore of version 1" in undone


def test_cli_wording_names_the_shell_command(two_versions):
    kept_restore_then_undone_partial_restore()
    refused = invoke("undo", expected_exit=1)
    assert "Run `claude-cfg undo --earlier` to undo it." in refused
    assert settings() == {"v": 1}


def test_nothing_older_left_says_so(plugin_name, two_versions):
    invoke("restore", "--point", "1")
    invoke("undo")
    refused = invoke("undo", expected_exit=1)
    assert "was already undone, so nothing was changed." in refused
    assert "There is no earlier restore left to undo." in refused
    assert "--earlier" not in refused
    assert settings() == {"v": 2}


def test_earlier_with_nothing_left_says_there_is_nothing(plugin_name, two_versions):
    invoke("restore", "--point", "1")
    invoke("undo")
    assert "There is no restore to undo." in invoke("undo", "--earlier", expected_exit=1)


def test_earlier_undoes_the_most_recent_restore_when_it_is_not_undone(plugin_name, two_versions):
    invoke("restore", "--point", "1")
    invoke("undo", "--earlier")
    assert settings() == {"v": 2}


def test_plain_undo_still_reverts_the_most_recent_restore(plugin_name, two_versions):
    invoke("restore", "--point", "1")
    invoke("restore", "--point", "2", "--only", "CLAUDE.md")
    invoke("undo")
    assert settings() == {"v": 1} and (claude_dir() / "CLAUDE.md").read_text() == "# a"


def test_help_describes_the_most_recent_restore_and_the_option():
    help_text = invoke("undo", "--help")
    assert "--earlier" in help_text
    assert "most recent" in help_text


UNDO_SKILL = Path(__file__).resolve().parent.parent / "skills" / "undo" / "SKILL.md"


def test_undo_skill_goes_further_back_only_after_a_clear_yes():
    text = UNDO_SKILL.read_text()
    frontmatter, body = text.split("---", 2)[1:]
    assert "allowed-tools" not in frontmatter, "the permission prompt covers every undo"
    assert "most recent" in frontmatter
    assert "Never go further back on your own." in body
    assert "only when the user asks in so many words" in body
    question = body.index('"Undo this earlier restore now?"')
    assert body.index("Show which restore it is") < question < body.index("Go on only after a clear yes")
    assert body.index("Run `config-history undo`.") < body.index("Run `config-history undo --earlier`")
