# A chosen history folder that is present but emptied is not caught by the missing-folder guard, and the next save starts again at version 1

Status: OPEN · Priority: LOW · Type: gap in a guard, reasoned from the code · Cost: none

> Found 2026-11-29 by the independent review of the history folder feature
> (reviewer: Fable 5.2, read-only, scratch folders only). Not fixed in 0.3.0.
> Lines below are as of commit `842dbdb`; fixes for other findings are being
> written now and will move them. Reasoned from the code, not reproduced.
> The guard itself is covered by `tests/test_folder_unavailable.py`; this ticket
> is about the case that guard does not see.

## Symptom

The guard that stops a save into a missing history folder checks only that the
folder and this computer's subfolder exist. If the subfolder exists but its files are
gone (a sync app that removed the local copies, a wiped folder), the history lists
no versions, and the next save writes version 1 again, with nothing said.

## Evidence

Reasoned from the code, not reproduced.

The guard only tests for folders, `claude_cfg/history_folder.py:116-132` (`folder_problem`):

```
if not settings.folder.is_dir():
    return f"the history folder {settings.folder} is not available"
if not settings.computer_folder.is_dir():
    return (f"this computer's folder {settings.computer_id} is missing from the history "
            f"folder {settings.folder}")
return None
```

The save path asks it before every automatic save, `claude_cfg/autosave_setup.py:87`
(`storage_problem=lambda: folder_problem(cfg)`), used at `claude_cfg/autosave_manager.py:106`;
the session hook reports it at most once a day, `claude_cfg/session_hook_manager.py:110-114`.
The provider has the same shape, `claude_cfg/providers/local.py:40-42`
(`_require_root`: `not self._root.is_dir()`), and `list_keys` returns `[]` for a root
that exists with nothing in it (`claude_cfg/providers/local.py:55-59`).

With no keys listed, the next id is 1, `claude_cfg/snapshot_store.py:214-216`
(`return max(ids) + 1 if ids else 1`).

The sync state, which this computer keeps outside the history folder, still names a
version: `claude_cfg/sync_state.py:25-34` (`SyncState`: `snapshot_key`, `snapshot_id`,
`content_hash`), stored at `config_dir() / "state.json"` (`claude_cfg/paths.py`, `state_file`). So the two disagree: the state says version N was last synced, the
history lists none. Nothing compares them.

The tests remove whole folders only, never their contents: `tests/test_folder_unavailable.py:46`
(`shutil.rmtree(drive.parent)`) and `:59` (`shutil.rmtree(subfolder)`). No test empties
the subfolder and leaves it in place.

## Why it matters

Low. A wiped history is already a loss the tool cannot undo, and the new version 1 is
a correct copy of the current config. What is wrong is the silence: the user is not
told that the history they had is gone, and a later restore by number may find a
version 1 that is newer than the one they remember. If the sync app brings the old
files back afterwards, they and the new version 1 would clash on the same number (see
`going-back-to-a-chosen-folder-after-use-default-no-copy-is-refused-for-good.md` for
what that looks like).

## Scope to decide

- Refuse a save, and report it the way a missing folder is reported, when the
  recorded sync state names a version and the history lists none.
- OR leave as is.

No code change made by this ticket. It is an observation on the record.
