# On a computer whose tool folder was copied, a `folder use` that fails before the config is written leaves an orphan subfolder when the cleanup cannot remove it, because the new id was never kept for the retry

Status: OPEN · Priority: LOW · Type: gap, narrow, reasoned from the code and not reproduced · Cost: none

> Reported by the final check reviewer (Fable 5.2, read-only) on 2026-11-30 and
> filed on 2026-12-01 after reading the code. Lines are as of commit `1ffcba0`.
> Not the same failure as
> `a-crash-between-the-config-write-and-the-new-computer-id-leaves-saving-refused-and-an-orphan-subfolder.md`:
> that ticket is about a stop AFTER the config was written and BEFORE the new id was
> kept (the config names the new subfolder, the id file still holds the old id). This
> one is about a failure BEFORE the config is written, when the cleanup then cannot
> take away what the attempt made. In this one the config still names the old
> subfolder, nothing names the new one, and the id file is untouched. The guard
> is decision row 29 in `docs/DECISIONS.md`. A note on that other ticket: since `6489c51`
> an error (not a kill) after the config write is already handled, because the wrapper
> commits the new id when the config names it (`claude_cfg/machine_bound_folder_switch.py:47-50`),
> and its text, written against `8d676c0`, predates that; a kill or power cut in
> that window is still open. The limits of detecting a copy are in
> `the-copied-tool-folder-guard-misses-two-clones-from-before-it-and-machines-that-share-an-id.md`.
> Related: `folder-scan-marks-another-computers-subfolder-as-this-computer-on-a-copied-tool-folder.md`
> (closed).

## Symptom

On a copied computer, `folder use` makes a new id and a new subfolder for it in the
chosen folder, copies versions in, and only then writes the config. If it fails in
between (the copy stops on a read error, the chosen folder goes away, the disk fills),
the cleanup removes what the attempt made. When it cannot remove something (the sync app
holds a file, the folder went read-only, the chosen folder cannot be reached at all),
the new subfolder stays, with whatever versions were copied into it.

On a computer that was not copied, the retry finds the same subfolder again: the id
file is kept in exactly this case, so the retry reuses the id and the subfolder.
On a copied computer the id the attempt used was never written to the id file, so there
is nothing to keep. The id is forgotten, the next `folder use` makes a third id and a
third subfolder, and the second one stays as an orphan that `folder scan` lists as
another computer's history, possibly with a copy that is not encrypted although the user
chose encryption. Saving stays refused throughout (the old fingerprint still does not
match), and the error line names where the leftovers are.

## Evidence

Reasoned from the code, not reproduced.

What the code says it keeps and why, `claude_cfg/switch_leftovers.py:8-12`:

```
- this computer's id file, unless the chosen folder is reachable and the
  switch's subfolder is gone. A new id on the retry would leave the
  subfolder behind as an orphan that ``folder scan`` lists as another
  computer, possibly holding a copy without encryption although the user
  chose encryption. With the same id the retry uses that subfolder again.
```

The keep rule watches the id FILE, `claude_cfg/switch_leftovers.py:46-47`
(`watch_id_file`, `keep_when=self._id_file_needed`) and `:56-59`, called at
`claude_cfg/history_folder_manager.py:157` with `self._deps.id_store.path`. On a copied
computer the id file exists already (it was copied along with the tool folder) and holds
the OTHER computer's id, so the entry is recorded as existing and is never removed or
kept: it protects nothing.

The id this attempt uses on a copy lives only in memory,
`claude_cfg/machine_binding.py:121-125` (`MachineBoundIdStore.load_or_create` makes a
new id with `make_new_computer_id()` and keeps it in `_pending_id` while the tool folder
looks copied) and is written only by `commit()` (`:127-131`). The wrapper commits on a
failure only when the config on disk already names the pending id,
`claude_cfg/machine_bound_folder_switch.py:47-50`:

```
except BaseException:
    if self._config_names(bound_ids.pending_id):
        bound_ids.commit()
    raise
```

A failure before the config write fails that test, so the pending id is dropped, and the
next attempt's `load_or_create` makes a new one (`claude_cfg/machine_binding.py:122-123`).
The subfolder was made under the dropped id (`claude_cfg/history_folder_manager.py:158-166`,
the target is `chosen / <id>`).

The cleanup that did not manage to remove it: `CreatedPaths.remove_new`
(`claude_cfg/folder_switch_guard.py:117-129`) removes written files and then only empty
folders, with `rmdir`, so one file the sync app holds keeps the whole subfolder, and
`SwitchLeftovers._where_note` (`claude_cfg/switch_leftovers.py:83-94`) says so in the
error line.

What the tests cover: when the cleanup works, a failed `folder use` on a copied computer
leaves no orphan (`tests/test_folder_switch_cleanup.py:246-272`, which checks that the
chosen folder holds only the other computer's subfolder, twice in a row); a version the
cleanup cannot remove, an unreachable folder and a sync app's file keep the id on a
computer that was not copied (`tests/test_folder_switch_leftovers.py:89`, `:134`,
`:175`); an interrupt after the config write on a copied computer keeps the new id
(`tests/test_folder_switch_leftovers.py:216`). No test combines a copied computer with a
cleanup that cannot remove.

## Why it matters

Low. It needs a copied tool folder, a `folder use` that fails before the config write,
and a cleanup that also fails, which together are rare. Nothing the user had is lost: the
other computer's subfolder is never written, the config and the id file are unchanged,
and saving stays refused, as it was. What remains is an extra subfolder in the chosen
folder, listed by `folder scan` as another computer's history, and, as the docstring
quoted above says, possibly a copy without encryption although the user chose it. The
error line already says where the leftovers are, which is how a user can find and delete
them.

## Scope to decide

- Keep the pending id when the cleanup could not remove everything, so the retry on a copied computer reuses the second subfolder the way a retry on any other computer does (write it to the id file, or to a pending file the next `load_or_create` reads, only when `CreatedPaths.stayed` is not empty).
- OR on the next `folder use`, look in the chosen folder for the subfolder a failed attempt left, if it can be told apart from another computer's history, and reuse it.
- OR leave as is, and accept one orphan subfolder, named in the error line, in a rare double failure.

No code change made by this ticket. It is an observation on the record.
