# `status` says nothing about an undo that stopped with files not put back, and its next step can be to save the half-undone state

Status: OPEN · Priority: LOW · Type: gap, reasoned from the code and not reproduced · Cost: none

> Reported by the final check reviewer (Fable 5.2, read-only) on 2026-11-30 and
> filed on 2026-12-01 after reading the code. Lines are as of commit `1ffcba0`. The
> unfinished-undo record came with `7136981`. Related:
> `the-backup-of-an-unfinished-undo-can-be-pruned-after-ten-newer-restores.md` (the
> same record, a different gap: it is pruned like any other backup),
> `undo-still-stops-half-way-when-putting-a-saved-file-back-is-refused-as-unsafe.md`
> (a case where the undo stops without recording anything) and
> `undo-marks-the-backup-undone-even-when-created-files-could-not-be-removed.md`.

## Symptom

When `undo` cannot write a saved file back, it records that in the backup and tells the
user once, in its own output: "Partly undid ... Could not put back X, so this undo is
not finished. Run `undo` again once they can be written." After that, nothing else
shows it. `status`, the command a user runs to ask where things stand, does not read
the backups at all. It reports the last restore as the last sync state, lists the files
the undo did put back as local changes, and, when only local changes exist, ends with
"Next: ... to save this machine's changes". Saving at that point would record the
half-undone mix as a new version.

The same silence covers the other unfinished kind: an undo run with `--files-only`,
which leaves the MCP servers to a later undo.

## Evidence

Reasoned from the code, not reproduced.

How an unfinished undo is recorded. `UndoManager._record_outcome`
(`claude_cfg/undo_manager.py:144-156`): when `result.not_put_back` is not empty it calls
`BackupManager.mark_unfinished` and returns before the sync state is put back and before
`mark_undone`. `mark_unfinished` sets `files_not_put_back` on the backup manifest
(`claude_cfg/backup_manager.py:237-245`; the field is `:69`), so `undone_at` stays empty.
The only readers of that field are the undo code itself: `changed_since_pull` for the
retry (`claude_cfg/undo_manager.py:243-246`) and `UndoFileReverter`
(`claude_cfg/undo_files.py:59-64`). The only place it is shown to a person is the undo
output, `claude_cfg/cli/restore_output.py:164-168`.

What `status` reads. `status_command` calls `core.status`
(`claude_cfg/cli/status_command.py:52-57`), which builds the result from the tracked
files, the sync state and the backend listing only (`claude_cfg/core.py:287-309`,
`compute_sync_status`). The modules that use `BackupManager` are `core.py` (for restore),
`pull_manager.py`, `undo_manager.py`, `undo_selection.py` and `backup_manager.py`; none
of `sync_status.py`, `cli/status_command.py` or `cli/status_output.py` mentions backups or
undo. `print_status` (`claude_cfg/cli/status_output.py:41-54`) prints the last save or
restore, the local changes, the remote line and the next step.

Why the state looks the way it does. An unfinished undo leaves the sync state alone: the
module docstring says "the sync state is left for the run that finishes"
(`claude_cfg/undo_manager.py:12-14`). So `status` still reads the restore as the last
sync: `Last restored: version N ...` (`claude_cfg/cli/status_output.py:63-67`). The files
the undo put back differ from that restored state, so they show under `Local changes`,
and `suggest_action` answers PUSH when only local changes exist
(`claude_cfg/sync_status.py:123-133`), which prints the save step
(`claude_cfg/cli/status_output.py:25-28`). The start-of-session notice does not read
backups either (a search of `claude_cfg/session_start_notice.py` and
`claude_cfg/daily_notice.py` for backups and undo finds nothing).

No test covers it: a search of the status tests for `files_not_put_back`, `unfinished`
and `Partly undid` finds none.

## Why it matters

Low. The user was told at the time of the undo, the command that finishes it is the one
named in that output, and nothing is lost: the saved copies stay in the backup. The gap
is that the information is shown once and then lives only in a manifest file. A user who
closes the terminal, or runs the undo from the plugin and reads only the summary Claude
gives, comes back to a `status` that looks like an ordinary set of local changes and
suggests saving, which would store a version that is neither the restore nor the state
before it. The pruning ticket named above makes the same record easier to lose.

## Scope to decide

- Have `status` look at the newest backup with a part left to undo (`has_part_to_undo`, `claude_cfg/backup_manager.py:131-137`) and print one line when it is unfinished, naming the files and the command that finishes it, and let that line replace the "save" step in the next-step text.
- OR show it in the start-of-session notice instead, or as well, since that is the line users see most.
- OR leave as is, and rely on the output of the undo itself.

No code change made by this ticket. It is an observation on the record.
