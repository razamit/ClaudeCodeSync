# `undo` marks the backup as undone even when some files the restore created could not be removed, so a second undo cannot retry them

Status: OPEN · Priority: LOW · Type: gap, reasoned from the code · Cost: none

> Update 2026-11-30, what changed in `7136981` (fix: close the second review of
> the restore fixes: redirects in prose, undo that cannot finish, Windows names
> and deletes through symlinks). Lines as of 8d676c0.
> 1. The last paragraph of Why it matters is out of date. A failing `unlink` is
> now caught: `SafeDeleter.delete_or_explain` returns the reason instead of
> raising (`claude_cfg/restore_writer.py:110-113`), and `remove_created` lists
> the file in `not_removed` while it is still there
> (`claude_cfg/undo_files.py:68-78`). Undo no longer stops half way on it
> (`tests/test_undo_unfinished.py:65`).
> 2. The removal and write-back moved from `undo_manager.py` to
> `claude_cfg/undo_files.py` (`UndoFileReverter`). When a saved file could not
> be PUT BACK (`result.not_put_back` is not empty), undo now calls
> `BackupManager.mark_unfinished` (`claude_cfg/backup_manager.py:237-247`):
> `undone_at` stays empty, `files_not_put_back` records the names, the sync
> state is not rewound, and a second `undo` retries
> (`claude_cfg/undo_manager.py:144-156`; `tests/test_undo_unfinished.py:92`).
> 3. What did not change, the subject of this ticket: when only created files
> could not be removed, `result.not_put_back` is empty, so `_record_outcome`
> goes on to restore the sync state and call `mark_undone`
> (`claude_cfg/undo_manager.py:155-156`). `not_removed` is never looked at
> there. The test pins it: after a created file could not be removed, the
> next `core.undo()` raises `AlreadyUndoneError`
> (`tests/test_undo_unfinished.py:65-76`, the last two lines). So the retry
> is still missing for that case, and the file names are still only shown in
> the output.

> Noticed on 2026-11-29 during the fixes that followed the independent review of
> the setup feature, reported by an implementer and checked against the code here.
> Reasoned from the code, not reproduced: nothing was run. Not fixed in 0.3.0. Lines are as
> of commit `b58ba24`. Same shape as `undo-marks-mcp-part-done-when-a-command-fails.md` (there
> for MCP commands). Related, different: `undo-leaves-an-emptied-folder-behind.md` (a folder left
> after a successful removal).

## Symptom

When undo refuses to remove a file that the restore created, it now says so and names the file.
The refusals are the deleter's safety rules (`claude_cfg/restore_writer.py:56-65`, `may_delete`): a name
not in normal form, an excluded path, a path outside the tracked roots, a path that resolves outside the
Claude folder, or something that is not a file or a symlink. It still marks the whole backup as undone. Running `undo` again
answers that the restore was already undone, so the file can only be removed by hand.

## Evidence

Reasoned from the code, not reproduced.

The removal records a refusal or failure in `not_removed`, `claude_cfg/undo_manager.py:258-266`:

```
for relative_path in manifest.created:
    if deleter.delete(relative_path):
        result.removed.append(relative_path)
    elif _still_there(self._target_dir / relative_path):
        result.not_removed.append(relative_path)
```

`undo` then goes on regardless and marks the backup, `claude_cfg/undo_manager.py:130-135`:

```
self._remove_created_files(manifest, result)
...
self._backups.mark_undone(record, mcp_reverted=not result.mcp_left_pending)
```

`mark_undone` sets `undone_at` (`claude_cfg/backup_manager.py:224-231`). A backup counts as having
something left to undo only when `undone_at` is empty or the MCP part is pending
(`claude_cfg/backup_manager.py:128-134`, `has_part_to_undo`), so plain `undo` refuses with
`AlreadyUndoneError` (`claude_cfg/undo_selection.py:46-47`) and `undo --earlier` skips the record
(`claude_cfg/backup_manager.py:217-222`).

The file names are shown to the user (`claude_cfg/cli/restore_output.py:145-149`: "Still there, undo
could not remove these files the restore added: ..."). No test covers a non-empty `not_removed`:
the only reference in the tests is an assertion that it is empty
(`tests/test_awkward_file_names.py:120`).

## Why it matters

Small. The restored files and the saved ones are back, and the user is told which files stayed.
What is lost is the retry: a file undo left stays until the user deletes it, and the backup's
record says the undo is complete. A refusal by those rules does not go away on a second attempt
unless something changed (a symlink replaced, a root added), so the gain from a retry is small.
An error while removing a file that `may_delete` accepted is not caught here: `unlink` raises
(`claude_cfg/restore_writer.py:71`) and undo stops before `mark_undone`, so the backup is not marked done in that case (what a rerun then does was not traced).

## Scope to decide

- Leave `undone_at` empty while `not_removed` is not empty and record the remaining names in the manifest, so a second `undo` retries only those.
- OR keep the current behaviour and add a line to the output saying the file has to be removed by hand and that undo will not try again.

No code change made by this ticket. It is an observation on the record.
