# Changing encryption on the folder the history is already in reads, and for encrypted versions decrypts, every version twice

Status: OPEN · Priority: LOW · Type: performance, reasoned from the code · Cost: none

> Noticed on 2026-11-29 during the fixes that followed the independent review of
> the setup feature, reported by an implementer and checked against the code here.
> Reasoned from the code, not reproduced or timed: nothing was run. Not fixed in
> 0.3.0. Lines are as of commit `b58ba24`. Related by area:
> `folder-use-stops-on-one-damaged-version-with-no-way-to-skip-it.md` (the same copy step).

## Symptom

`config-history folder use FOLDER` with a different encryption choice than the one in use,
for a folder this computer already saves to, goes through the whole copy step although
the source and the target are the same folder. Every version is found "already there" and
is checked by reading it from the target and then reading it again from the source. When the
versions are encrypted, each of those two reads decrypts. It works, and it is slow on a long
history.

## Evidence

Reasoned from the code, not reproduced.

A changed choice is not "the current setup", so the switch carries on
(`claude_cfg/history_folder_manager.py:143-152`, `_is_current_setup` is false, then `_copy_into`).
The source store is built from the current config and points at the same folder as the target
provider (`claude_cfg/history_folder_manager.py:243-251`, `_copy_into`; `source_store` is
`core.build_snapshot_store`, `claude_cfg/cli/folder_commands.py:80-81`).

`HistoryCopyManager.copy_all` finds every source version already in the target
(`claude_cfg/history_copy.py:84-96`) and calls `_count_existing` for each
(`claude_cfg/history_copy.py:114-131`), which does two reads:

1. `self._target.download(present.key)` at line 117, then a decrypt at line 126
   (`_open_left_encrypted`, when turning encryption off) or line 128 (`_open_or_refuse`).
2. `self._read_source(entry)` at line 129, which calls `SnapshotStore.fetch`
   (`claude_cfg/history_copy.py:163-168`; `claude_cfg/snapshot_store.py:139-158`): another
   `download` of the same file and another decrypt.

When turning encryption on, the existing versions are plain, so there is no decrypt, only the
two reads of each file (`claude_cfg/history_copy.py:120-123`). Nothing is copied or re-encrypted
in either direction.

## Why it matters

Only the time of the switch, which grows with the number of versions and their size, and for
encrypted versions with one scrypt key derivation per decrypt, since each version has its own random salt (`claude_cfg/encryption.py:6-9`, `:78-79`). It holds the auto-save lock
for that time (see `a-folder-switch-longer-than-120-seconds-lets-an-automatic-save-take-its-lock.md`,
which is the reason the length matters). The result is correct.

## Scope to decide

- When the target folder is the folder the source store reads, skip the second read and compare nothing, or check each version once.
- OR decrypt once and hand the plain bytes to both sides of the comparison.
- OR accept it, since changing encryption on a folder is rare.

No code change made by this ticket. It is an observation on the record.
