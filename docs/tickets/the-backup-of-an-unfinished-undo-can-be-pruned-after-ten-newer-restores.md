# The backup of an unfinished undo, one where a saved file could not be put back, can be pruned after 10 newer restores like any other backup, which removes the only copy of that file

Status: OPEN · Priority: LOW · Type: gap, reasoned from the code and not reproduced · Cost: none

> Noticed on 2026-11-30 during the second fix round and its checks (reviewers:
> Fable 5.2, read-only; implementers: Opus 5.5), not fixed in 0.3.0. Lines are
> as of commit `8d676c0`. The unfinished-undo record came with `7136981`; the
> prune rule was written before it and was not widened to match. Related:
> `undo-marks-the-backup-undone-even-when-created-files-could-not-be-removed.md`
> (the record of an undo that finished) and `undo-marks-mcp-part-done-when-a-command-fails.md`.

## Symptom

When undo cannot write a saved file back, it keeps the backup open so a later undo
can try again (`files_not_put_back` is set and `undone_at` stays empty). Every
restore ends by pruning the backups folder to the newest `backups.keep` entries, 10 by
default. The prune spares only a backup whose MCP part is still to undo, not one with
files still to put back. So after ten more restores, the unfinished backup is deleted
with `shutil.rmtree`, and with it the saved copy of the file that was never put back,
which exists nowhere else.

## Evidence

Reasoned from the code, not reproduced.

The prune rule, `claude_cfg/backup_manager.py:256-265`:

```
def prune(self, keep: int) -> list[Path]:
    """Delete all but the newest ``keep`` backups, never one whose MCP part
    is still to undo. Returns what was removed."""
    removed = [
        record.path
        for record in self.list_backups()[max(keep, 1):]
        if record.manifest is None or not record.manifest.mcp_undo_pending
    ]
    for folder in removed:
        shutil.rmtree(folder, ignore_errors=True)
```

`mcp_undo_pending` is true only when the files were put back and the MCP servers were
not (`claude_cfg/backup_manager.py:89-92`: `undone_at is not None and has_mcp_changes
and mcp_reverted_at is None`). An unfinished undo has `undone_at` empty and
`files_not_put_back` set (`claude_cfg/backup_manager.py:237-247`, `mark_unfinished`), so
it is not covered. Other code does treat it as something to keep: `has_part_to_undo`
(`claude_cfg/backup_manager.py:131-137`) is true for it, which is what lets
`undo --earlier` find it.

The prune runs after every restore, `claude_cfg/pull_manager.py:152`, with the count from
`backups_keep_count` (`claude_cfg/config.py:90-104`, default `DEFAULT_BACKUPS_KEEP = 10`).
The only tests of the exemption cover the MCP case
(`tests/test_undo_mcp_pending.py:71`); the prune tests in `tests/test_backup_undo.py:106`
and `:116` keep only the newest ones. None has an unfinished undo.

## Why it matters

Low. It takes an undo that could not write a file back (a read-only file, a file in use
on Windows), then ten more restores without anyone running `undo --earlier`. At the end,
the one copy of that file's earlier content is gone, and the backup's record that an undo
is still open goes with it. The restored file is still on disk, so nothing the user
chose is lost; what is lost is the earlier content the unfinished undo existed to bring
back. The undo output already tells the user which files were not put back, so the user
has had a chance to act.

## Scope to decide

- Spare a backup with `files_not_put_back` set in `prune`, the way an MCP-pending one is spared, and say in the README's Backups paragraph that an unfinished undo keeps its backup until it finishes.
- OR leave, and say in the output of an undo that could not put a file back that the backup is removed after the next 10 restores and the file should be put back by hand before then.

No code change made by this ticket. It is an observation on the record.
