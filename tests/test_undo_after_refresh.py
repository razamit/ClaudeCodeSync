"""``undo`` after Claude Code refreshed a restored file by itself, and undo wording.

The verifier's scenario: restore a version with a real marketplace change,
so ``plugins/known_marketplaces.json`` is overwritten. Restart Claude Code;
it refreshes ``lastUpdated``. ``undo`` then stopped with "Changed since the
pull (1)" and asked for ``undo --force``.

Also the wording: inside the plugin ``undo`` says "restore", never "pull";
and after a restore that changed nothing (so no backup), ``undo`` does not
call an older restore "the most recent restore".
"""

import json

import pytest
from typer.testing import CliRunner

from claude_cfg.backup_manager import BackupManager
from claude_cfg.cli import app, output
from claude_cfg.default_history import load_or_create_config
from claude_cfg.paths import backups_dir, claude_dir
from claude_cfg.private_file import write_private_json
from claude_cfg.program_name import PROGRAM_NAME_ENV
from tests.sync_helpers import write_files

runner = CliRunner()
MARKETPLACES = "plugins/known_marketplaces.json"


def marketplaces_text(last_updated: str, repos: tuple = ("anthropics/official",)) -> str:
    return json.dumps({
        repo.split("/")[1]: {"source": {"source": "github", "repo": repo}, "lastUpdated": last_updated}
        for repo in repos
    }, indent=2)


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 300)


@pytest.fixture
def plugin_name(monkeypatch):
    monkeypatch.setenv(PROGRAM_NAME_ENV, "config-history")


def invoke(*args, expected_exit=0):
    result = runner.invoke(app, list(args))
    assert result.exit_code == expected_exit, result.output
    return " ".join(result.output.split())


@pytest.fixture
def restored_marketplace_change(isolated_home):
    """Version 1 has one marketplace, version 2 two; version 1 is then restored."""
    write_files(claude_dir(), {"CLAUDE.md": "# a", MARKETPLACES: marketplaces_text("2026-11-01")})
    load_or_create_config()
    invoke("save", "one")
    two = ("anthropics/official", "me/mine")
    write_files(claude_dir(), {MARKETPLACES: marketplaces_text("2026-11-02", two)})
    invoke("save", "two")
    invoke("restore", "--point", "1")
    assert "mine" not in (claude_dir() / MARKETPLACES).read_text()


def test_refreshed_timestamp_alone_does_not_block_undo(plugin_name, restored_marketplace_change):
    write_files(claude_dir(), {MARKETPLACES: marketplaces_text("2026-11-29")})
    undone = invoke("undo")
    assert "Undid the restore of version 1" in undone
    assert "mine" in (claude_dir() / MARKETPLACES).read_text()


def test_real_edit_after_the_restore_is_still_a_conflict(plugin_name, restored_marketplace_change):
    edited = ("anthropics/official", "someone/else")
    write_files(claude_dir(), {MARKETPLACES: marketplaces_text("2026-11-29", edited)})
    refused = invoke("undo", expected_exit=1)
    assert "Changed since the restore (1)" in refused and MARKETPLACES in refused
    assert "Changed since the pull" not in refused and "after the pull" not in refused


def test_backup_without_stable_hashes_behaves_as_before(restored_marketplace_change):
    record = BackupManager(backups_dir()).most_recent()
    assert record.manifest.written_stable_hashes, "a new backup records them"
    record.manifest.written_stable_hashes = None
    manifest_document = json.loads((record.path / "backup-manifest.json").read_text())
    del manifest_document["written_stable_hashes"]
    write_private_json(record.path / "backup-manifest.json", manifest_document)
    write_files(claude_dir(), {MARKETPLACES: marketplaces_text("2026-11-29")})
    refused = invoke("undo", expected_exit=1)
    assert MARKETPLACES in refused and "--force" in refused


def test_earlier_with_nothing_left_uses_plugin_words(plugin_name, isolated_home):
    write_files(claude_dir(), {"CLAUDE.md": "# a"})
    load_or_create_config()
    invoke("save", "one")
    refused = invoke("undo", "--earlier", expected_exit=1)
    assert "There is no restore to undo." in refused and "pull" not in refused


def test_cli_with_a_backend_keeps_its_words(isolated_home):
    from claude_cfg import config as cfg_mod

    cfg_mod.save({"storage": "local", "tracked": ["CLAUDE.md"],
                  "local": {"path": str(isolated_home / "store")}})
    assert "There is no pull to undo." in invoke("undo", "--earlier", expected_exit=1)


def test_already_undone_message_is_true_after_a_restore_that_changed_nothing(
    plugin_name, restored_marketplace_change
):
    invoke("undo")
    invoke("restore", "--point", "2")  # what undo already put back: no changes, no backup
    refused = invoke("undo", expected_exit=1)
    assert "The most recent restore that changed anything, of version 1" in refused
    assert "The most recent restore, of" not in refused
