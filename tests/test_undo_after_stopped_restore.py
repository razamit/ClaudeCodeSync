"""Undo after a restore that stopped part way.

The backup manifest is written from the plan before anything is changed,
and only corrected after every write and delete. A write that fails, or a
restore stopped by Ctrl-C, a kill or a power cut, leaves it listing every
planned write and delete as done. Undo must still put the folder back
without ``--force``: a file that is already as it was before the restore is
not a change since it, and is not written again. A file the stopped restore
never reached that the user edited afterwards is still a real conflict.

The restore below, from an exact snapshot, would write ``commands/0first.md``
(overwrite), then ``commands/a.md`` (overwrite), then ``commands/b.md``
(create), and then delete ``commands/extra1.md`` and ``commands/extra2.md``.
"""

import pytest

from claude_cfg import core, restore_writer
from claude_cfg.backup_manager import BackupManager
from claude_cfg.errors import UndoConflictError
from claude_cfg.paths import backups_dir, claude_dir
from tests.memory_provider import MemoryProvider
from tests.sync_helpers import push_from_other_machine, read_tree, write_files

CFG = {"storage": "local", "tracked": ["commands/"]}
FAILING_WRITE = "commands/a.md"


def provider_with_one_version() -> MemoryProvider:
    """Set up the local folder and push the snapshot the restore reads."""
    write_files(claude_dir(), {
        "commands/0first.md": "old first", "commands/a.md": "local a",
        "commands/extra1.md": "x1", "commands/extra2.md": "x2",
    })
    other = claude_dir().parent / "other-claude"
    write_files(other, {
        "commands/0first.md": "new first", "commands/a.md": "version a", "commands/b.md": "b",
    })
    provider = MemoryProvider()
    push_from_other_machine(provider, other, ["commands/"], "A")
    return provider


def restore_that_fails_on_a_write(monkeypatch, provider: MemoryProvider) -> None:
    """Run the restore with the write of ``FAILING_WRITE`` refused, the way
    a read-only file refuses it. Undo writes through its own import, so
    only the restore is affected."""
    real_write_inside = restore_writer.write_inside

    def refuse_one_write(target_dir, base, relative_path, content):
        if relative_path == FAILING_WRITE:
            raise PermissionError(13, "Permission denied", relative_path)
        return real_write_inside(target_dir, base, relative_path, content)

    monkeypatch.setattr(restore_writer, "write_inside", refuse_one_write)
    with pytest.raises(PermissionError):
        core.pull(1, CFG, provider, exact=True)
    monkeypatch.setattr(restore_writer, "write_inside", real_write_inside)


def restore_interrupted_after_the_first_delete(monkeypatch, provider: MemoryProvider) -> None:
    """Run the restore and stop it with Ctrl-C after its first delete."""
    real_deleter = restore_writer.SafeDeleter

    class InterruptAfterFirstDelete(real_deleter):
        deletes_done = 0

        def delete_or_explain(self, relative_path):
            if InterruptAfterFirstDelete.deletes_done:
                raise KeyboardInterrupt()
            InterruptAfterFirstDelete.deletes_done += 1
            return super().delete_or_explain(relative_path)

    monkeypatch.setattr(restore_writer, "SafeDeleter", InterruptAfterFirstDelete)
    with pytest.raises(KeyboardInterrupt):
        core.pull(1, CFG, provider, exact=True)
    monkeypatch.setattr(restore_writer, "SafeDeleter", real_deleter)


def newest_manifest():
    return BackupManager(backups_dir()).most_recent().manifest


def test_plain_undo_after_a_failed_write_puts_the_folder_back(monkeypatch):
    provider = provider_with_one_version()
    before = read_tree(claude_dir())
    restore_that_fails_on_a_write(monkeypatch, provider)
    assert read_tree(claude_dir())["commands/0first.md"] == b"new first"
    assert newest_manifest().deleted == ["commands/extra1.md", "commands/extra2.md"]

    result = core.undo()

    assert read_tree(claude_dir()) == before
    assert newest_manifest().undone_at is not None
    assert result.overridden_changes == []
    # Only the file the restore really wrote is written back; the files it
    # never reached are left as they are, and the file it never created
    # is neither removed nor reported.
    assert result.restored == ["commands/0first.md"]
    assert result.removed == [] and result.not_removed == [] and result.not_put_back == []


def test_plain_undo_after_ctrl_c_between_deletes_puts_the_folder_back(monkeypatch):
    provider = provider_with_one_version()
    before = read_tree(claude_dir())
    restore_interrupted_after_the_first_delete(monkeypatch, provider)
    tree = read_tree(claude_dir())
    assert "commands/extra1.md" not in tree and tree["commands/extra2.md"] == b"x2"
    assert newest_manifest().deleted == ["commands/extra1.md", "commands/extra2.md"]

    result = core.undo()

    assert read_tree(claude_dir()) == before
    assert newest_manifest().undone_at is not None
    assert result.overridden_changes == []
    assert "commands/extra1.md" in result.restored
    assert "commands/extra2.md" not in result.restored


@pytest.mark.parametrize(
    "edited_path",
    ["commands/extra1.md", "commands/a.md", "commands/b.md"],
    ids=["planned-delete", "planned-overwrite", "planned-create"],
)
def test_a_file_the_stopped_restore_never_reached_but_the_user_edited_is_a_conflict(
    monkeypatch, edited_path
):
    provider = provider_with_one_version()
    restore_that_fails_on_a_write(monkeypatch, provider)
    (claude_dir() / edited_path).write_text("edited after the failed restore")

    with pytest.raises(UndoConflictError) as conflict:
        core.undo()

    assert conflict.value.changed_files == [edited_path]
    assert (claude_dir() / edited_path).read_text() == "edited after the failed restore"
    assert newest_manifest().undone_at is None
