# `undo` still stops half way when putting a saved file back is refused as unsafe, because only `OSError` is caught, and the backup is then neither undone nor marked unfinished

Status: OPEN · Priority: LOW · Type: defect, reproduced on 2026-12-01 (first filed as a gap reasoned from the code) · Cost: none

> Noticed on 2026-11-30 during the second fix round and its checks (reviewers:
> Fable 5.2, read-only; implementers: Opus 5.5), not fixed in 0.3.0. Lines are
> as of commit `8d676c0`. Left over from `7136981`, which made undo finish when a
> file cannot be removed or written back (an `OSError`); this is the refusal that
> is not an `OSError`. Related:
> `undo-marks-the-backup-undone-even-when-created-files-could-not-be-removed.md`
> (a different case, where undo finishes but marks the backup undone) and
> `undo-leaves-an-emptied-folder-behind.md`.
> Docs, 2026-12-01: `176cc75` made SECURITY.md and README.md state this
> exception. The module docstrings at the top of `claude_cfg/undo_manager.py`
> and `claude_cfg/undo_files.py` still say a file that cannot be written back
> never stops the run; correct them with the fix for this ticket.

> Update 2026-12-01: reproduced by the independent check of `1ffcba0`, in five
> variants. See the section 2026-12-01 at the end. The Status line and the text
> below are kept as written on 2026-11-30.

## Symptom

Undo writes every saved copy back through `write_inside`, which refuses a destination
that resolves onto an excluded path. The refusal is `UnsafeSnapshotEntryError`, which
is not an `OSError`, so the loop that handles a failed write does not catch it. Undo
stops at that file: the files before it in the list are already back, the files after
it were never tried, the created files were not removed, and the backup is not
touched. A second `undo` then reports the files the first run put back as changed
since the restore, and asks for `--force`.

A way to get there: after a restore, a saved file such as `commands/a.md` is replaced
by a symlink to an excluded path such as `projects/a.md`. Undo's write would land on
`projects/a.md`, and `resolve_inside` refuses it.

## Evidence

Reasoned from the code, not reproduced.

The write-back loop catches `OSError` only, `claude_cfg/undo_files.py:59-63`:

```
try:
    write_inside(self._target_dir, base, relative_path, saved.read_bytes())
except OSError:
    result.not_put_back.append(relative_path)
    continue
```

The error class, `claude_cfg/errors.py:41`:

```
class UnsafeSnapshotEntryError(ClaudeCfgError, ValueError):
```

so it is a `ValueError` and a `ClaudeCfgError`, not an `OSError`. It is raised by
`resolve_inside` (`claude_cfg/restore_writer.py:217-233`, the exclusion check on the
resolved destination at `:229-232`), which `write_inside` calls first
(`claude_cfg/restore_writer.py:236-242`).

Nothing in `UndoManager.undo` catches it (`claude_cfg/undo_manager.py:109-142`):
`put_back` is called at `:137`, `remove_created` at `:138` and `_record_outcome` at `:141`,
so the exception skips the last two. `files_not_put_back` is still `None`, so on a
second run `changed_since_pull` does not use the "already back as before" rule that
only applies to an unfinished undo (`claude_cfg/undo_manager.py:243-246`), and a file
the first run wrote back differs from the hash the restore recorded.
The command prints the error through `reported_errors`
(`claude_cfg/cli/restore_commands.py:189-196`).

No test covers it: the undo tests that make a write fail use a read-only folder or
file (`tests/test_undo_unfinished.py:92`), which raises `PermissionError`, an
`OSError`. A search of the undo tests for `UnsafeSnapshotEntryError` finds nothing.

## Why it matters

Low. The case needs someone to put a symlink onto an excluded path between a restore
and its undo, and the refusal itself is the safe outcome: nothing is written onto
`projects/`. What it costs is the clean finish that `7136981` gave the other failures:
a half-done undo, no record of which files are still not put back, and a second
undo that needs `--force`. The copies in the backup are still there.

## Scope to decide

- Catch `ClaudeCfgError` (or `UnsafeSnapshotEntryError`) next to `OSError` in `put_back` and list the file in `not_put_back` with the refusal as its reason, so undo finishes the rest and `mark_unfinished` records it.
- OR leave as is, since the only way in is a symlink planted on purpose.

No code change made by this ticket. It is an observation on the record.

## 2026-12-01: reproduced by the independent check of `1ffcba0`

Reproduced by the independent check (Fable 5.2, read-only, scratch copy, macOS,
Python 3.12.10) on 2026-12-01, through the fake home in `tests/conftest.py`. Nothing
was run on Windows. Scratch tests (may be cleared by a reboot, so the steps and
output are written out here): `/private/tmp/claude-501/-Users-amitraz-Projects-Utilities-claude-cfg/6391ecb7-e87f-4b8f-8a4d-2bcd22394cc6/scratchpad/check-u1u2/tree/tests/test_check_q2.py`, variants T1, T2, T5, T5b and T8.
Priority stays LOW and the ticket is not fixed in 0.3.0.

What is new compared with the text above:

- It is no longer only reasoned from the code. Five variants reproduce it. All triggers are symlinks the user creates after the restore.
- Example T5: `commands/sub` is replaced by a symlink to an outside folder after the restore. Plain undo and `--force` both give `UnsafeSnapshotEntryError: Refusing unsafe zip entry: 'commands/sub/deep.md'`, and `undone_at` stays None. The outside folder is untouched in every case, so the refusal itself is safe.
- T1: the run stops after it has already put back `commands/a.md`, and `files_not_put_back` is not set. This is the half-done state described above, now seen in a run.
- The message is the wrong picture for the user. It speaks of a zip entry, but the user did not touch a zip: a folder or file in the Claude folder became a symlink.
- Where the code is, at `1ffcba0`: `claude_cfg/undo_files.py:66-70`, the `try` around `write_inside` catches only `OSError` (line 68).

The reviewer's smallest fix, as an option under Scope to decide: catch
`UnsafeSnapshotEntryError` there too and append the file to `result.not_put_back`.
A clearer message than "zip entry" is a separate choice.

Related, new: `undo-can-write-through-a-symlink-that-now-sits-at-a-path-the-restore-deleted-onto-another-file-in-the-claude-folder.md`
(same function, the case where the write is not refused and lands on another file).

