# `undo` puts a saved file back with a plain write and not through a temporary name, so a stop in the middle of the write leaves a truncated file

Status: OPEN · Priority: LOW · Type: gap, reasoned from the code and not reproduced · Cost: none

> Reported by the final check reviewer (Fable 5.2, read-only) on 2026-11-30 and
> filed on 2026-12-01 after reading the code. Lines are as of commit `1ffcba0`. The
> reviewer raised it for undo; the code that writes is shared with `restore`, see
> the evidence. Same kind of gap, in another place, as
> `sftp-upload-is-not-written-to-a-temporary-name.md` (an upload straight to the final
> name). Related by area:
> `undo-still-stops-half-way-when-putting-a-saved-file-back-is-refused-as-unsafe.md`
> and `a-restore-that-cannot-write-one-file-stops-half-way-and-the-backup-still-lists-the-files-it-never-wrote.md`,
> which are about a write that is refused or fails and returns, not about a process that stops
> during the write.

## Symptom

Undo writes each saved copy over the live file in one `write_bytes` call, which opens
the file for writing, empties it, and then writes. If the process is stopped between
the empty and the end of the write (a kill, a power cut, a full disk, a Ctrl-C at that
moment), the file on disk is empty or cut short. Nothing is written to a temporary name
first, and nothing is renamed into place. The same is true for a reader that opens the
file during the write: Claude Code reading `settings.json` while undo rewrites it can
see an empty or partial file.

After such a stop the backup is not marked unfinished (the process never got to
`mark_unfinished`), so the next plain `undo` finds the cut file different from what the
restore left, reports it as changed after the restore, and asks for `--force`. The saved
copy is still in the backup, so `--force` finishes it.

## Evidence

Reasoned from the code, not reproduced.

Undo's write, `claude_cfg/undo_files.py:66-70`:

```
try:
    write_inside(self._target_dir, base, relative_path, saved.read_bytes())
except OSError:
    result.not_put_back.append(relative_path)
    continue
```

`write_inside` (`claude_cfg/restore_writer.py:142-148`) resolves the destination, makes
the parent folder and ends in:

```
destination.write_bytes(content)
```

(`claude_cfg/restore_writer.py:147`). `Path.write_bytes` opens the destination for writing
(which truncates it) and writes in place; there is no temporary file and no `os.replace`.

`restore` writes through the same call: `RestoreWriter.apply` calls `write_inside` at
`claude_cfg/restore_writer.py:78`. So an interrupted restore can cut a file the same way,
and in that case the cut file is the one the backup was meant to protect: its previous
bytes are in the backup, and `undo` puts them back.

The tool already has the pattern elsewhere. `write_private_bytes`
(`claude_cfg/private_file.py:33-51`) writes `<name>.<pid>.<random>.partial`, then
`os.replace(partial_path, path)`, and removes the partial file on any failure; the
config (`claude_cfg/config.py:173`), the sync state (`claude_cfg/sync_state.py:76`),
the backup manifest (`claude_cfg/backup_manager.py:272`) and the computer id
(`claude_cfg/computer_id.py:107`) go through it. The writer of Claude's own
`settings.json` does the same and copies the existing file's mode onto the temporary
file before the rename (`claude_cfg/claude_settings_file.py:50-56`,
`_keep_existing_mode`). The place that writes Claude's files in place is
`write_inside`. The extraction helper `extract_zip` also writes in place
(`claude_cfg/snapshot.py:133`), but nothing in `claude_cfg/` calls it any more; its
docstring says pull goes through a restore plan instead (`claude_cfg/snapshot.py:113-118`).

No test covers it: the undo tests that make a write fail use a read-only folder or file
(`tests/test_undo_unfinished.py:92`), which fails before anything is truncated.

## Why it matters

Low. It needs the process to stop inside a short write, and the data is not lost: the
backup holds the saved copy and `--force` writes it again. What it costs is an unclean
state on exactly the files a user cares about (settings, hooks, skills), and, for a
reader that opens the file mid-write, a moment where the file is empty. The restore and
undo run in a command the user starts, not in a hook, so a time limit does not stop them,
unlike the SFTP case in the ticket named above.

## Scope to decide

- Write to a temporary name beside the destination and `os.replace` it in `write_inside`, so both undo and restore are covered. Two things a rename changes and an in-place write does not: an overwritten file keeps its permission bits today (the docstring of `RestoreWriter.apply` says so, `claude_cfg/restore_writer.py:63-68`), which the settings writer named above handles by copying the mode first, and the destination is resolved through symlinks before the write (`resolve_inside`, `:132`), so the temporary file must sit beside the resolved path, not the link.
- OR leave as is, and accept the `--force` path after a stop in the write.

No code change made by this ticket. It is an observation on the record.
