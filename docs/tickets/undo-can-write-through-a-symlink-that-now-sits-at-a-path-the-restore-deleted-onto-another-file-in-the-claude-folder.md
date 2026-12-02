# Undo can write a saved file through a symlink that now sits at a path the restore deleted, onto another file inside the Claude folder

Status: OPEN · Priority: LOW · Type: defect, reproduced · Cost: none

> Found by the independent check (Fable 5.2, read-only, scratch copy) of commit
> `1ffcba0` on 2026-12-01 and not fixed in 0.3.0, by the rule that medium or
> higher is fixed and low gets a ticket. Lines are as of `1ffcba0`. It is the same
> kind of damage as the `debug/latest` report that `1ffcba0` fixed on the restore
> side, now on the undo side. Related:
> `undo-still-stops-half-way-when-putting-a-saved-file-back-is-refused-as-unsafe.md`
> (same function, `put_back`, a different refusal) and
> `undo-puts-saved-files-back-with-a-plain-write-and-not-through-a-temporary-name-so-a-stop-in-the-middle-leaves-a-truncated-file.md`
> (same write call).

## Symptom

`restore --exact` deletes a file by its own name. Undo puts that file back with
`write_inside`, which follows a final symlink as long as it stays inside the Claude
folder. If a symlink was created at the deleted path after the restore, undo writes
the saved bytes to wherever the link points, which can be another live file in the
folder. The write never leaves the Claude folder.

Three ways to get there:

- A new symlink to a new file, then `undo --force`: the live file is overwritten
  through the link.
- A symlink to `settings.json`, then `undo --force`: `settings.json` is replaced.
- A dangling symlink, then plain `undo` with no `--force`: nothing is reported as
  changed, and undo creates the link's target file.

A symlink that the restore deleted also comes back from undo as a regular file.

## Evidence

Reproduced by the independent check of 2026-12-01. Nothing was run on Windows. The
tests use the fake home in `tests/conftest.py`. Scratch tests (may be cleared by a
reboot, so the steps and output are written out here):
`/private/tmp/claude-501/-Users-amitraz-Projects-Utilities-claude-cfg/6391ecb7-e87f-4b8f-8a4d-2bcd22394cc6/scratchpad/check-u1u2/tree/tests/test_check_q2.py`.

T4. Tracked `debug/` holds `debug/latest -> debug/s1.txt`. `restore --exact` deletes
both (the gate allows a symlink that is the file itself and points inside). Then a
new `debug/s2.txt` and `debug/latest -> s2.txt` are created.
- Plain undo: `UndoConflictError ['debug/latest']`, a true conflict.
- `undo --force`: succeeds, and `debug/s2.txt` now reads `session one log`. The live
  file was overwritten through the link.

T3. After the restore, `commands/extra.md -> settings.json` is made. `undo --force`
leaves `settings.json` containing `EXTRA`.

T3b. After the restore, a dangling `commands/extra.md -> history.jsonl`. Plain undo,
no `--force`, reports no conflict and creates `history.jsonl` containing `EXTRA`.

Why T3b is silent: `changed_since_pull` checks the deleted files with
`(self._target_dir / p).exists()` (`claude_cfg/undo_manager.py:242`). `exists()`
follows links, so it is False for a dangling link and the path counts as unchanged.
The module already has `still_there()` (`claude_cfg/undo_files.py:99`) for this.

Why the write goes through: in `put_back`, `claude_cfg/undo_files.py:55-74`, the
loop over `manifest.overwritten + manifest.deleted` calls
`write_inside(self._target_dir, base, relative_path, saved.read_bytes())` at line 67
(inside the `try` at 66, which catches only `OSError` at 68). `write_inside` resolves
the final component, so a link at a deleted path is followed. For an entry from
`manifest.deleted` the restore removed the name itself, but undo writes to wherever
the name points now.

## Why it matters

Low. It needs a symlink created at a deleted path after the restore and before the
undo, and in the overwrite cases also `--force`. The damage stays inside the Claude
folder and is the user's own link. What it costs is a live file replaced by an older
copy (T4, T3), or a file created without any conflict message (T3b). The backup
still holds the original files.

## Scope to decide

The reviewer's smallest fix, as an option:

- In `put_back`, for an entry from `manifest.deleted` whose current path is a symlink, unlink the link first and write the file under its own name. AND in `changed_since_pull`, use `still_there()` instead of `.exists()` so a dangling link counts as a change.
- OR leave as is, since the only way in is a symlink made on purpose between restore and undo.

Open point if the first option is chosen: a symlink that the restore deleted comes
back from undo as a regular file. Decide whether that is acceptable or whether the
backup should record the link.

No code change made by this ticket. It is an observation on the record.
