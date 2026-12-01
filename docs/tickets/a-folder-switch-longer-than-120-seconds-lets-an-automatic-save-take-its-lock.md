# A folder switch that runs longer than 120 seconds lets an automatic save treat the switch's lock as stale and take it

Status: OPEN · Priority: LOW · Type: gap in a lock, reasoned from the code · Cost: none

> Noticed on 2026-11-29 during the fixes that followed the independent review of
> the setup feature, reported by an implementer and checked against the code here.
> Not reproduced: nothing was run. Not fixed in 0.3.0. Lines are as of commit
> `b58ba24`. Related by area, not the same defect:
> `folder-use-stops-on-one-damaged-version-with-no-way-to-skip-it.md` (the copy
> step, which is the long-running part).

## Symptom

`folder use` and `folder use-default` hold the same lock file as an automatic save
(`autosave.lock` in the tool folder) for the whole switch. The lock counts as stale
once its file is older than 120 seconds, and nothing ever refreshes the file while the
switch runs. A switch that copies a large history can take longer than that. An
automatic save that starts after 120 seconds then judges the lock stale, deletes it,
takes it, and saves into the history while the switch is copying from it and about to
change the config.

## Evidence

Reasoned from the code, not reproduced.

The stale time, `claude_cfg/exclusive_lock.py:18`:

```
DEFAULT_STALE_AFTER_SECONDS = 120.0
```

The lock file is written once, when it is created (`claude_cfg/exclusive_lock.py:54-64`,
`_create`), and the stale test compares that file's modification time with the clock
(`claude_cfg/exclusive_lock.py:66-71`, `_is_stale`). No code touches the file again
while the holder runs. A caller that finds the file older than 120 seconds removes it and
creates its own (`claude_cfg/exclusive_lock.py:39-47`, `try_acquire`).

Where the switch takes the lock: `SwitchLock.held` (`claude_cfg/folder_switch_guard.py:26-42`)
calls `try_acquire` and keeps the lock until the `finally` that releases it. Both switches
run inside it: `claude_cfg/history_folder_manager.py:128` (`use_folder`) and
`claude_cfg/history_folder_manager.py:172` (`use_default`). The lock file is the auto-save
one, `ExclusiveFileLock(autosave_lock_file())` at `claude_cfg/cli/folder_commands.py:95`, with the
default stale time, and `autosave_lock_file()` is `config_dir() / "autosave.lock"`
(`claude_cfg/paths.py:111-113`).

The automatic save asks for the same file, `claude_cfg/autosave_manager.py:96`
(`self._lock.try_acquire()`), built by `claude_cfg/autosave_setup.py:91` with the same default.

What runs inside the switch is slow for a large history: `HistoryCopyManager.copy_all`
(`claude_cfg/history_copy.py:84-100`) reads each version, writes the copy and reads it back
before the next one (`_copy_one` and `_verify`, `claude_cfg/history_copy.py:175-202`), and for an
encrypted history every read decrypts.

A second effect follows from `release` (`claude_cfg/exclusive_lock.py:49-52`): it deletes the
file at the path whenever this process believes it holds the lock, so when the switch ends it
removes the lock file the automatic save created.

## Why it matters

It needs a switch longer than two minutes and an automatic save starting in that time
(a session start or end in another Claude Code window). The result is one save written
into a history that is being copied, which the copy may or may not have already read. The
switch then changes the config and the saved state is carried over from the copy
(`claude_cfg/history_folder_manager.py:287-297`, `_carry_state`), so a version saved in the
meantime can be missing from the new folder. Nothing already saved is deleted. The code's own
docstring accepts a small stale-lock race for a crashed holder
(`claude_cfg/exclusive_lock.py:1-9`); this one needs no crash.

## Scope to decide

- Refresh the lock file's modification time while the switch runs (a thread, or a touch between versions in the copy loop).
- OR give the switch a much longer stale time than the automatic save uses.
- OR store the holder's process id in the file (it is already written) and treat the lock as stale only when that process is gone.
- OR accept it, since a switch that long is rare.

No code change made by this ticket. It is an observation on the record.
