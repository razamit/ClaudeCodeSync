"""A delete the gate refuses, or that fails, is not recorded as done.

The checker's scenarios: the backup of ``restore --exact`` was made from
the planned deletes before any delete ran, and never corrected. So a
delete that failed (``agents/`` read-only) or that the gate refused
(``notes -> debug``, ``skills -> plugins/marketplaces/acme/skills``) stayed
in the backup as deleted. Undo then reported the untouched file as changed
since the restore; ``undo --force`` wrote the restore-time copy of
``debug/latest`` over the live file through the symlink, or stopped half
way on the excluded landing and could never finish.
"""

import os
import sys
from contextlib import contextmanager

import pytest

from claude_cfg import core
from claude_cfg.backup_manager import BackupManager
from claude_cfg.cli import output
from claude_cfg.cli.restore_output import print_pull_preview
from claude_cfg.paths import backups_dir, claude_dir
from tests.memory_provider import MemoryProvider
from tests.sync_helpers import push_from_other_machine, read_tree, write_files

pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0,
    reason="needs symlinks and POSIX permissions that the user cannot override",
)

CLONE = "plugins/marketplaces/acme/skills"
DEBUG_REASON = "it leads to debug/latest, which is never deleted through a symlink"


@contextmanager
def read_only_folder(path):
    os.chmod(path, 0o555)
    try:
        yield
    finally:
        os.chmod(path, 0o755)


def version_from_other_computer(roots: list[str], files: dict[str, str]) -> MemoryProvider:
    other = claude_dir().parent / "other-claude"
    write_files(other, files)
    provider = MemoryProvider()
    push_from_other_machine(provider, other, roots, "A")
    return provider


def newest_backup():
    return BackupManager(backups_dir()).most_recent()


def restore_into_debug_through_notes() -> tuple[dict, MemoryProvider]:
    """``notes -> debug`` on this computer; the version also adds
    ``commands/new.md``, so the restore has something to back up."""
    cfg = {"storage": "local", "tracked": ["notes/", "commands/"]}
    write_files(claude_dir(), {"debug/latest": "live at restore time"})
    provider = version_from_other_computer(
        ["notes/", "commands/"], {"notes/a.txt": "from version", "commands/new.md": "new"}
    )
    os.symlink(claude_dir() / "debug", claude_dir() / "notes")
    return cfg, provider


def test_a_delete_the_system_refused_is_not_in_the_backup_and_undo_finishes():
    cfg = {"storage": "local", "tracked": ["commands/", "agents/"]}
    provider = MemoryProvider()
    write_files(claude_dir(), {"commands/a.md": "a", "agents/b.md": "b"})
    core.push("one", cfg, provider)
    write_files(claude_dir(), {"commands/extra.md": "x", "agents/extra.md": "x"})
    with read_only_folder(claude_dir() / "agents"):
        result = core.pull(1, cfg, provider, exact=True)
    assert "could not be removed" in result["refused_delete_reasons"]["agents/extra.md"]
    record = newest_backup()
    assert record.manifest.deleted == ["commands/extra.md"]
    assert sorted(read_tree(record.files_dir)) == ["commands/extra.md"]

    undone = core.undo()
    assert undone.restored == ["commands/extra.md"] and undone.overridden_changes == []
    assert newest_backup().manifest.undone_at is not None
    assert (claude_dir() / "agents/extra.md").read_text() == "x"


def test_undo_never_writes_through_a_symlink_onto_a_denied_file():
    cfg, provider = restore_into_debug_through_notes()
    result = core.pull(1, cfg, provider, exact=True)
    assert result["refused_delete_reasons"] == {"notes/latest": DEBUG_REASON}
    record = newest_backup()
    assert record.manifest.deleted == []
    assert not (record.files_dir / "notes/latest").exists()

    write_files(claude_dir(), {"debug/latest": "live at restore time\nplus lines written since"})
    undone = core.undo()
    assert undone.overridden_changes == [] and undone.removed == ["commands/new.md"]
    assert (claude_dir() / "debug/latest").read_text() == (
        "live at restore time\nplus lines written since"
    )
    assert newest_backup().manifest.undone_at is not None


def test_undo_after_a_refused_delete_into_an_excluded_folder_finishes():
    cfg = {"storage": "local", "tracked": ["skills/", "commands/"]}
    write_files(claude_dir(), {
        f"{CLONE}/a.md": "plugin a", f"{CLONE}/b.md": "plugin b", "commands/old.md": "old",
    })
    provider = version_from_other_computer(["skills/", "commands/"], {
        "skills/a.md": "from version", "commands/new.md": "new", "commands/old.md": "changed",
    })
    os.symlink(claude_dir() / CLONE, claude_dir() / "skills")
    core.pull(1, cfg, provider, exact=True)
    assert newest_backup().manifest.deleted == []

    undone = core.undo()
    assert undone.restored == ["commands/old.md"] and undone.removed == ["commands/new.md"]
    assert newest_backup().manifest.undone_at is not None
    assert read_tree(claude_dir() / "commands") == {"old.md": b"old"}
    assert read_tree(claude_dir() / CLONE) == {"a.md": b"plugin a", "b.md": b"plugin b"}


def test_the_plan_leaves_a_refused_delete_out_of_delete_and_says_why():
    cfg, provider = restore_into_debug_through_notes()
    prepared = core.prepare_pull(1, cfg, provider, exact=True)
    assert prepared.plan.to_delete == []
    assert prepared.plan.refused_deletes == {"notes/latest": DEBUG_REASON}


def test_the_preview_lists_a_refused_delete_with_its_reason_not_under_delete(capsys, monkeypatch):
    monkeypatch.setattr(output.console, "width", 300)
    cfg, provider = restore_into_debug_through_notes()
    print_pull_preview(core.prepare_pull(1, cfg, provider, exact=True), show_all=True)
    lines = capsys.readouterr().out.splitlines()
    assert "Delete (0)" in lines
    assert not any(line.strip() == "- notes/latest" for line in lines)
    assert f"  notes/latest: not deleted, {DEBUG_REASON}" in lines


def test_the_confirmation_shows_a_refused_delete_beside_the_real_ones(monkeypatch):
    from claude_cfg.cli.restore_commands import _confirm_deletions

    monkeypatch.setattr(output.console, "width", 300)
    cfg = {"storage": "local", "tracked": ["notes/", "commands/"]}
    write_files(claude_dir(), {"debug/latest": "live", "commands/extra.md": "x"})
    provider = version_from_other_computer(["notes/", "commands/"], {
        "notes/a.txt": "v", "commands/a.md": "v",
    })
    os.symlink(claude_dir() / "debug", claude_dir() / "notes")
    prepared = core.prepare_pull(1, cfg, provider, exact=True)
    assert prepared.plan.to_delete == ["commands/extra.md"]
    with output.console.capture() as captured:
        _confirm_deletions(prepared, assume_yes=True, show_all=True)
    lines = captured.get().splitlines()
    assert "  - commands/extra.md" in lines
    assert f"  notes/latest: not deleted, {DEBUG_REASON}" in lines


def test_diff_names_a_local_extra_an_exact_restore_would_not_delete(capsys, monkeypatch):
    from claude_cfg.cli.restore_output import print_plan

    monkeypatch.setattr(output.console, "width", 300)
    cfg, provider = restore_into_debug_through_notes()
    print_plan(core.prepare_pull(1, cfg, provider), show_all=True, list_only_local=True)
    assert f"  notes/latest: not deleted, {DEBUG_REASON}" in capsys.readouterr().out.splitlines()


def test_a_normal_restore_preview_does_not_mention_refused_deletes(capsys, monkeypatch):
    monkeypatch.setattr(output.console, "width", 300)
    cfg, provider = restore_into_debug_through_notes()
    print_pull_preview(core.prepare_pull(1, cfg, provider), show_all=True)
    assert "not deleted" not in capsys.readouterr().out


def restore_result(refused: list[str], reasons: dict[str, str]) -> dict:
    return {
        "id": 1, "timestamp": "2026-11-30T10:00:00Z", "created": 0, "overwritten": 0,
        "deleted": 1, "unchanged": 0, "refused_deletes": refused,
        "refused_delete_reasons": reasons, "backup_dir": "/backups/1", "from_other_machine": False,
    }


def test_the_count_line_leaves_out_refusals_that_have_their_own_reason(capsys, monkeypatch):
    monkeypatch.setattr(output.console, "width", 300)
    reason = "it could not be removed (Permission denied)"
    output.print_restore_result(restore_result(["agents/extra.md"], {"agents/extra.md": reason}))
    lines = capsys.readouterr().out.splitlines()
    assert not any("Skipped deleting" in line for line in lines)
    assert f"  Did not delete agents/extra.md, {reason}." in lines


def test_the_count_line_counts_only_refusals_without_a_reason(capsys, monkeypatch):
    monkeypatch.setattr(output.console, "width", 300)
    reason = "it could not be removed (Permission denied)"
    refused = ["agents/extra.md", "commands/gone.md"]
    output.print_restore_result(restore_result(refused, {"agents/extra.md": reason}))
    lines = capsys.readouterr().out.splitlines()
    assert ("  Skipped deleting 1 file(s) that are excluded, outside the tracked folders, "
            "or behind a symlink.") in lines
