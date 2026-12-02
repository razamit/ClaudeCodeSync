# `undo` of a restore made before a history-folder switch prints "The sync state was left as it is, because a later push or pull already moved it"

Status: OPEN · Priority: LOW · Type: defect, wrong message, read only · Cost: none

> Reported 2026-11-29 by an implementer as a one-line note. Evidence below was
> gathered by reading the code at commit `842dbdb`. Not reproduced by a run. Related
> by area: `undo-stops-when-claude-code-refreshed-a-restored-marketplace-file.md`
> (a different undo check).

## Symptom

A restore is made. Later the user switches the history folder (`folder use` or
`folder use-default`). Then `undo` of that earlier restore puts the files back and
prints a dim line saying the sync state was left because a later push or pull moved
it past the snapshot. No push or pull happened, so the line is false, and the state is
not put back.

## Evidence

The line, `claude_cfg/cli/restore_output.py:128-132`:

```
    if not result.state_restored and not result.files_already_undone and not result.sync_state_untouched:
        console.print(
            "  [dim]The sync state was left as it is, because a later push or pull "
            "already moved it past this snapshot.[/dim]"
        )
```

It is printed whenever `_restore_state_if_current` returns False for a reason other
than a partial restore or a restore from another history. That function,
`claude_cfg/undo_manager.py:185-197`:

```
        if manifest.left_sync_state:
            return False
        current = self._state_store.load()
        if current is None or current.snapshot_key != manifest.snapshot_key:
            return False
```

The folder switch changes what that comparison sees, in `claude_cfg/history_folder_manager.py:195-205`
(`_carry_state`):

```
        if report is None:
            store.restore(None)            # state file removed
            return
        state = store.load()
        if state is not None and state.snapshot_key in report.key_map:
            store.save(replace(state, snapshot_key=report.key_map[state.snapshot_key]))
```

So after a switch, either:

- the state file is gone (after `--replace-backend`, or `use-default --no-copy`, `report is None`), so `current is None`; or
- the state key was rewritten to the copy's key. A copy keeps its name and changes only the extension to follow the target's encryption (`claude_cfg/history_copy.py:127`: `key = base_key(entry.key) + (ENCRYPTED_EXTENSION if encrypted else PLAIN_EXTENSION)`), so when the switch turned encryption on or off the key now ends `.zip.enc` or `.zip`, while the backup manifest of the earlier restore still holds the old key.

Either way `snapshot_key != manifest.snapshot_key` and the message fires. When the switch
keeps the same encryption, the key is unchanged (`tests/test_history_copy.py:34` asserts
`report.key_map[entry.key] == entry.key`) and undo behaves as before.

Test coverage: `tests/test_undo_binding.py:45-58` covers the message for a real later
push. `grep -l "undo"` over the tests that exercise `use_folder`/`use_default`
(`tests/test_folder_use.py`, `tests/test_history_copy.py`, `tests/test_two_computers_one_folder.py`)
finds no undo in any of them. Nothing tests undo across a switch.

A second effect, read from the code and not run: where the key was rewritten and the
comparison does match, `store.restore(manifest.previous_state)` writes back a state whose
`snapshot_key` is the pre-switch key, which is not remapped.

## Why it matters

The files are put back correctly; only the closing line is wrong, and it tells the user
something untrue about their history. It would also be reached by anyone who restores,
then moves to an encrypted synced folder, then undoes. The earlier-state restore is
simply skipped, so the next `status` compares against the carried state.

## Scope to decide

- Compare the state and the manifest by key without the `.zip`/`.zip.enc` extension (the same `base_key` used by the copy).
- OR record the switch in the backup manifests (or remap them in `_carry_state`) so they follow the key.
- OR word the line for the case where no later push or pull is known to have happened.
- Add a test: restore, switch folder with a change of encryption, undo.

No code change made by this ticket. It is an observation on the record.
