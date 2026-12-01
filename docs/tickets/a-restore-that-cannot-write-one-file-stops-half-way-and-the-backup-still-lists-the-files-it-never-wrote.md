# A restore that cannot write one file stops half way, and its backup still lists the files it never wrote, so a plain `undo` reports conflicts and needs `--force`

Status: OPEN · Priority: LOW (was MEDIUM until 2026-12-01) · Type: defect, reproduced on 2026-12-01; the main symptom is fixed, the rest is open · Cost: none

> Update, 2026-12-01: the independent check of `1ffcba0` (Fable 5.2, read-only,
> scratch copy) reproduced this, and also with Ctrl-C between two deletes. The
> main symptom is fixed in `176cc75`: a file that is already as it was before
> the restore is never a conflict and is never written again, so a plain `undo`
> puts back a restore that stopped part way, with no `--force`, and a real edit
> made after the stop is still reported as a conflict
> (`tests/test_undo_after_stopped_restore.py`, 5 tests, all failing before the
> fix; suite `1452 passed in 112.39s`). The fix is on the undo side on purpose,
> because it also covers a kill and a power cut, which correcting the manifest
> after a failed write would not. Decision row 33.
> Still open, which is why the ticket stays: (1) the manifest of a stopped
> restore still lists everything that was planned, not what was done; (2) its
> MCP record still holds the planned MCP changes, which never ran, so `undo`
> may try to revert MCP servers the restore never changed. Point (2) was read
> from the code by the implementer (Opus 5.5) and not run. The text below is as
> filed and describes the state before `176cc75`.

> Reported by the final check reviewer (Fable 5.2, read-only) on 2026-11-30 and
> filed on 2026-12-01 after reading the code. Lines are as of commit `1ffcba0`.
> Left out of 0.3.0 on purpose: the final fix round (`1ffcba0`) corrected the
> backup for deletes that did not happen (`BackupManager.keep_only_done_deletes`,
> `claude_cfg/backup_manager.py:252-268`, called at `claude_cfg/pull_manager.py:151`)
> and did not do the same for writes. Not the same as
> `undo-still-stops-half-way-when-putting-a-saved-file-back-is-refused-as-unsafe.md`:
> that ticket is about `undo` writing a saved copy back (`undo_files.py`), this one
> is about the restore writing a snapshot file into the Claude folder
> (`restore_writer.py`). They share the helper `write_inside` and nothing else, and a
> fix for one does not touch the other. Related by effect:
> `undo-marks-the-backup-undone-even-when-created-files-could-not-be-removed.md`.

## Symptom

`restore` writes the files of a version one by one. If one write fails (a read-only
folder, a file another program holds open on Windows, a full disk, a permission
error), the exception leaves the loop and the command. The files before it are
written, the files after it were never tried, nothing is deleted, and the sync state
is not recorded. That part is a clean stop.

The backup taken just before is the problem. It was written from the whole plan, so
its manifest names every file the restore meant to change, not the ones it changed.
A plain `undo` then compares each of those files with the hash the restore would
have left, finds the files that were never written different, and stops with
"These files changed after the restore" and a list of files the restore never
touched. The user has to run `undo --force` to get past it, with a list that blames
edits they did not make.

## Evidence

Reasoned from the code, not reproduced.

The backup is created before anything is written, from the full plan,
`claude_cfg/backup_manager.py:184-199`: `overwritten=list(plan.to_overwrite)`,
`deleted=list(plan.to_delete)`, `created=list(plan.to_create)` and
`written_hashes={p: sha256_hex(plan.content_to_write[p]) for p in plan.files_to_write}`.
The call, `claude_cfg/pull_manager.py:146-149`.

The write loop has no handler, `claude_cfg/restore_writer.py:74-83`:

```
for relative_path in plan.files_to_write:
    ...
    destination = write_inside(plan.target_dir, base, relative_path, content)
```

`write_inside` ends in `destination.write_bytes(content)`
(`claude_cfg/restore_writer.py:147`), so an `OSError` goes straight up through
`RestoreWriter.apply` and `PullManager.apply` (`claude_cfg/pull_manager.py:150`).
The line that corrects the manifest, `self._backups.keep_only_done_deletes(backup, applied.deleted)`
(`:151`), never runs, and the sync state line (`:153-154`) never runs either. The
destinations are checked before the backup is taken (`check_destinations`, `:143`),
so the refusal for an unsafe name cannot reach this point; an `OSError` can.

What the next `undo` sees, `claude_cfg/undo_manager.py:235-247` (`changed_since_pull`):

- a file in `created` that was never written is missing, so `file_sha256` is None and
  differs from `written_hashes`;
- a file in `overwritten` that was never written still has its old bytes, which differ
  from `written_hashes`;
- a file in `deleted` that was never deleted still exists, so the last line adds it.

`undo` raises `UndoConflictError` for any non-empty list unless `force` is set
(`claude_cfg/undo_manager.py:128-134`). With `--force`, undo writes the saved copies
back (the same bytes the files already hold) and `remove_created` finds nothing to
remove, so `--force` ends cleanly.

The MCP part has the same shape. The manifest's MCP record is set at creation
(`claude_cfg/backup_manager.py:194`) and trimmed to what happened only after the
commands run (`claude_cfg/pull_manager.py:176-190`, `_apply_mcp`), which comes after
the file loop. A restore that stopped in the loop leaves the full record, and an
`undo` would try to revert servers the restore never changed
(`claude_cfg/undo_manager.py:125-127`). Not traced to the end: each revert command
is run and reports its own failure.

No test covers it. `tests/test_refused_delete_backup.py` covers a delete that failed
and a delete the gate refused, which is the case `1ffcba0` fixed; a search of the
restore and undo tests (`tests/test_restore*.py`, `tests/test_backup_undo.py`,
`tests/test_cli_restore.py`) for a write that fails finds none.

## Why it matters

Medium, because it sits on the path a user takes after something went wrong, and the
message misleads. Nothing is lost: the backup holds a copy of every file the restore
overwrote or deleted, `--force` finishes, and the sync state was never moved, so the
tool still knows where the machine stands. What fails is the plain `undo`, which
exists to be the safe way back. It asks the user to override a safety check, and the
files it names as "changed after the restore" are the ones the restore never reached.
A user who reads the list as their own edits may stop there.

Not as bad as the undo ticket named above: nothing is written onto a path the tool
refuses, and the failure is an ordinary `OSError`.

## Scope to decide

- Correct the manifest after a failed write the way `keep_only_done_deletes` does for deletes: list as written, overwritten or created only the files that were written, drop the saved copies of the rest, and save the manifest, before the exception goes on.
- OR catch the `OSError` in the write loop, list the file in the result as not written, finish the other writes the way undo does for put-back (`undo_files.py`), and record the outcome in the backup, so the restore finishes instead of stopping.
- OR leave as is, and have the `undo` conflict message say that a restore which stopped on an error may list files it never touched.

No code change made by this ticket. It is an observation on the record.
