# On a computer whose tool folder was copied, a crash after `folder use` writes the config but before the new computer id is kept leaves saving refused, and the next `folder use` makes a third id and leaves the second subfolder as an orphan

Status: OPEN · Priority: LOW · Type: gap, narrow crash window, heals itself, reasoned from the code and not reproduced · Cost: none

> Noticed on 2026-11-30 during the second fix round and its checks (reviewers:
> Fable 5.2, read-only; implementers: Opus 5.5), not fixed in 0.3.0. Lines are
> as of commit `8d676c0`. The guard is decision row 29 in `docs/DECISIONS.md`;
> its known limits are in
> `the-copied-tool-folder-guard-misses-two-clones-from-before-it-and-machines-that-share-an-id.md`,
> which is about clones it cannot detect, not about an interrupted switch.

## Symptom

When the tool folder was copied from another computer (Migration Assistant, a backup
restore, a disk clone), `folder use` gives this computer a new id and switches to a new
subfolder. The config is written first, naming the new subfolder. The new id and this
machine's fingerprint are kept afterwards, in a separate step. If the process dies in
between (a kill, a power cut, a Ctrl-C at that moment, or an error raised after the
config write), the config names the new subfolder while the id file and the fingerprint
still hold the old values. Then:

- Saving stays refused, because the old fingerprint still does not match this machine.
- The next `folder use` finds the tool folder still looks copied, makes a third id
  instead of reusing the second, and switches to a third subfolder. The second
  subfolder, with the versions the first attempt copied into it, stays where it is.

## Evidence

Reasoned from the code, not reproduced.

The two steps, `claude_cfg/machine_bound_folder_switch.py:35-41`:

```
bound_ids = MachineBoundIdStore(self._ids, self._binding)
result = self._manager_factory(bound_ids).use_folder(raw_folder, choice, replace_backend)
bound_ids.commit()
return result
```

`use_folder` writes the config (`claude_cfg/history_folder_manager.py:268-275`,
`_switch`: `self._deps.save_config(updated)`) and then carries the sync state
(`:301-311`, `_carry_state`) before it returns. Anything that ends the process, or
raises, between the config write and `commit()` skips line 40.

The id the config names is only pending. `MachineBoundIdStore.load_or_create`
(`claude_cfg/machine_binding.py:116-120`) returns a fresh id and keeps it in memory
while the tool folder looks copied; only `commit()` writes it
(`claude_cfg/machine_binding.py:122-126`: `self._ids.save(self._pending_id)`, then
`self._binding.keep_current()`). The class's own docstring says the old id and the old
fingerprint stay until then, which is meant for a switch that fails before the config
is written.

Saving is refused while the fingerprint differs and the config names a chosen folder:
`MachineBindingManager.check_before_save` (`claude_cfg/machine_binding.py:67-83`) returns
`chosen_folder and current != kept`, and `settings_copied` (`:63-65`) says the same for the
other callers. The retry makes a third id because `load_or_create` calls
`make_new_computer_id()` again whenever `copied_here()` is true (`:117-119`).

What the tests cover: a switch that fails before the config is written keeps saving
refused (`tests/test_copied_tool_folder.py:232`); an interrupt right after the config
write removes nothing the config names (`tests/test_folder_switch_cleanup.py:171`), but
that test is not on a copied tool folder and does not look at the id file or the
fingerprint. No test interrupts between the config write and the commit of the bound ids.

## Why it matters

Low, and it mends itself. The window is short and only on a computer
whose tool folder was copied. Nothing is lost: the first subfolder (the other
computer's) was never written, the second holds a full copy of the versions, and the
third `folder use` copies from the second into the third. What the user sees is saves
refused with the "settings were copied" notice, which already points at the setup
skill, and one extra computer subfolder in the chosen folder that `folder scan` lists
as another computer's history.

## Scope to decide

- Write the new id and the fingerprint before the config, in a way a retry can undo (for example write the id to a pending file the config write then renames), so no crash leaves the config ahead of the id.
- OR on the next `folder use`, reuse the id that the config's current subfolder already carries when it matches the pending shape, instead of making a third.
- OR leave, and accept one orphan subfolder in a rare crash.

No code change made by this ticket. It is an observation on the record.
