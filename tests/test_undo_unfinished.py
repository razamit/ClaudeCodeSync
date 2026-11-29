"""Undo and an exact restore finish when a file cannot be removed or
written, and an undo that could not put a file back can be run again.

The checker's scenario: a restore created ``agents/z.md`` and
``commands/new.md``; with ``agents/`` read-only, ``undo`` raised
``PermissionError`` half way: ``commands/new.md`` was never tried, the
backup was not marked undone, and the next undo reported the files the
first run had put back as changed since the restore.
"""

import os
import sys
from contextlib import contextmanager

import pytest

from claude_cfg import core
from claude_cfg.backup_manager import BackupManager
from claude_cfg.cli import output
from claude_cfg.cli.restore_output import print_undo_result
from claude_cfg.errors import AlreadyUndoneError, UndoConflictError
from claude_cfg.paths import backups_dir, claude_dir, state_file
from claude_cfg.restore_writer import SafeDeleter
from claude_cfg.sync_state import SyncStateStore
from tests.memory_provider import MemoryProvider
from tests.sync_helpers import write_files

pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0,
    reason="needs POSIX permissions that the user cannot override",
)

CFG = {"storage": "local", "tracked": ["CLAUDE.md", "commands/", "agents/"]}


@contextmanager
def read_only(path, mode):
    os.chmod(path, mode)
    try:
        yield
    finally:
        os.chmod(path, 0o755 if path.is_dir() else 0o644)


def restore_that_creates_and_overwrites() -> MemoryProvider:
    """Version 1 has ``commands/new.md``, ``agents/z.md`` and its own
    ``CLAUDE.md`` and ``commands/a.md``; restoring it over version 2
    creates the first two and overwrites the others."""
    provider = MemoryProvider()
    write_files(claude_dir(), {"CLAUDE.md": "# one", "commands/a.md": "a one",
                               "commands/new.md": "new", "agents/z.md": "z"})
    core.push("one", CFG, provider)
    (claude_dir() / "commands/new.md").unlink()
    (claude_dir() / "agents/z.md").unlink()
    write_files(claude_dir(), {"CLAUDE.md": "# two", "commands/a.md": "a two"})
    core.push("two", CFG, provider)
    core.pull(1, CFG, provider)
    return provider


def newest_backup_manifest():
    return BackupManager(backups_dir()).most_recent().manifest


def test_undo_finishes_when_a_created_file_cannot_be_removed():
    restore_that_creates_and_overwrites()
    with read_only(claude_dir() / "agents", 0o555):
        undone = core.undo()
    assert undone.removed == ["commands/new.md"]
    assert undone.not_removed == ["agents/z.md"]
    assert sorted(undone.restored) == ["CLAUDE.md", "commands/a.md"]
    assert (claude_dir() / "CLAUDE.md").read_text() == "# two"
    assert not (claude_dir() / "commands/new.md").exists()
    with pytest.raises(AlreadyUndoneError):
        core.undo()


def test_an_exact_restore_finishes_and_records_the_sync_state_when_a_delete_fails():
    provider = MemoryProvider()
    write_files(claude_dir(), {"commands/a.md": "a", "agents/b.md": "b"})
    entry_key = core.push("one", CFG, provider)["key"]
    write_files(claude_dir(), {"commands/extra.md": "x", "agents/extra.md": "x"})
    with read_only(claude_dir() / "agents", 0o555):
        result = core.pull(1, CFG, provider, exact=True)
    assert result["deleted"] == 1
    assert result["refused_deletes"] == ["agents/extra.md"]
    assert result["refused_delete_reasons"]["agents/extra.md"].startswith("it could not be removed")
    assert not (claude_dir() / "commands/extra.md").exists()
    assert SyncStateStore(state_file()).load().snapshot_key == entry_key


def test_undo_that_cannot_write_a_file_back_finishes_the_rest_and_stays_open():
    restore_that_creates_and_overwrites()
    with read_only(claude_dir() / "commands/a.md", 0o444):
        undone = core.undo()
    assert undone.not_put_back == ["commands/a.md"]
    assert undone.restored == ["CLAUDE.md"]
    assert sorted(undone.removed) == ["agents/z.md", "commands/new.md"]
    assert not undone.state_restored
    manifest = newest_backup_manifest()
    assert manifest.undone_at is None and manifest.files_not_put_back == ["commands/a.md"]
    assert (claude_dir() / "commands/a.md").read_text() == "a one"


def test_running_undo_again_finishes_without_calling_earlier_work_a_change():
    restore_that_creates_and_overwrites()
    state_before_restore = newest_backup_manifest().previous_state
    with read_only(claude_dir() / "commands/a.md", 0o444):
        core.undo()
    again = core.undo()
    assert again.overridden_changes == []
    assert again.restored == ["commands/a.md"] and again.removed == []
    assert again.not_put_back == [] and again.state_restored
    assert (claude_dir() / "commands/a.md").read_text() == "a two"
    assert SyncStateStore(state_file()).load().to_dict() == state_before_restore
    assert newest_backup_manifest().undone_at is not None
    with pytest.raises(AlreadyUndoneError):
        core.undo()


def test_an_edit_after_the_unfinished_undo_still_stops_the_retry():
    restore_that_creates_and_overwrites()
    with read_only(claude_dir() / "commands/a.md", 0o444):
        core.undo()
    write_files(claude_dir(), {"CLAUDE.md": "# edited after undo"})
    with pytest.raises(UndoConflictError) as raised:
        core.undo()
    assert raised.value.changed_files == ["CLAUDE.md"]


def test_the_unfinished_undo_says_so_in_one_line(capsys, monkeypatch):
    monkeypatch.setattr(output.console, "width", 300)
    restore_that_creates_and_overwrites()
    with read_only(claude_dir() / "commands/a.md", 0o444):
        print_undo_result(core.undo())
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("Partly undid the pull of snapshot #1 ")
    assert lines[0].endswith(": 1 file(s) put back, 2 removed.")
    assert ("  Could not put back commands/a.md, so this undo is not finished. "
            "Run `claude-cfg undo` again once they can be written.") in lines
    assert not any("sync state was left" in line for line in lines)


def test_a_folder_that_cannot_be_removed_after_its_last_file_is_left(tmp_path):
    write_files(tmp_path, {"commands/sub/x.md": "x"})
    with read_only(tmp_path / "commands", 0o555):
        assert SafeDeleter(tmp_path, ["commands"]).delete("commands/sub/x.md")
    assert (tmp_path / "commands/sub").is_dir()
    assert not (tmp_path / "commands/sub/x.md").exists()
