# A failed folder switch removes a dangling symlink at the key file path, because the cleanup guard counts it as a file the switch made

Status: OPEN · Priority: LOW · Type: gap, reasoned from the code and not reproduced · Cost: none

> Reported by the final check reviewer (Fable 5.2, read-only) on 2026-11-30 and
> filed on 2026-12-01 after reading the code. Lines are as of commit `1ffcba0`. The
> cleanup guard came with the switch cleanup work (`folder_switch_guard.py`, then
> `switch_leftovers.py` in the third-round fix `6489c51`). Related by area:
> `a-tool-home-inside-a-tracked-part-of-the-claude-folder-would-capture-the-key-file.md`
> and `use-default-no-copy-does-not-find-the-key-for-encrypted-versions-already-in-the-default-folder.md`
> (both about the key file, neither about the cleanup).

## Symptom

`folder use` (and `folder use-default`) with encryption makes the tool's own key file,
`history-folder.key` in the tool folder, and removes it again if the switch fails. The
guard decides "this switch made it" by asking whether the path exists before the
switch, and that question says no for a symlink whose target is missing (a dangling
symlink). When the key file path holds such a symlink, for example a link into a
folder on a drive that is not mounted, the switch tries to create the key, is refused
because something is there, and then the cleanup deletes the symlink as if it were the
switch's own file.

The error the user reads says the opposite: "A key file already exists at <path>; it
was left as it is." The link is gone after it.

## Evidence

Reasoned from the code, not reproduced.

The guard remembers a watched file with `Path.exists()`,
`claude_cfg/folder_switch_guard.py:108-111`:

```
def _remember(self, kind: str, path: Path, keep_when: Optional[Callable[[], bool]]) -> bool:
    is_new = not path.exists()
    self._entries.append(_Entry(kind, path, not is_new, keep_when))
```

`Path.exists()` follows symlinks, so for a dangling link it is False, `is_new` is True
and the entry is recorded as not existing before (`existed=False`).

The key file is watched before the key is prepared,
`claude_cfg/history_folder_manager.py:253-257` (`_prepare_key`:
`plan.leftovers.watch_key_file(self._deps.key_setup.tool_key_path)`, then
`self._deps.key_setup.prepare(plan.choice, chosen_folder)`), which
`claude_cfg/switch_leftovers.py:49-51` passes to `CreatedPaths.watch`.

The key setup asks the same question, `claude_cfg/history_key_setup.py:101`
(`existed = self._tool_key_path.exists()`), gets False, and creates the file,
`claude_cfg/history_key_setup.py:105-106` (`write_new_key_file`) or, with `--key-file`,
`claude_cfg/history_key_file.py:158-172` (`install_key_copy`, whose own
`destination.exists()` is False too). Both end in `_write_exclusive`,
`claude_cfg/history_key_file.py:85-91`:

```
descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, PRIVATE_FILE_MODE)
except FileExistsError:
    raise KeyFileError(f"A key file already exists at {path}; it was left as it is.") from None
```

`O_CREAT | O_EXCL` does not follow a symlink and fails with `EEXIST` for a dangling one,
so the call raises `KeyFileError`. That happens inside the guarded block
(`claude_cfg/history_folder_manager.py:149`, `cleaned_up_on_failure`; `:192` for `use-default`), the config
was not written, so `SwitchCleanup.after_failure` calls `CreatedPaths.remove_new`
(`claude_cfg/folder_switch_guard.py:181-185` and `:117-129`). The entry has
`existed=False`, its `keep_when` (`SwitchLeftovers._key_file_needed`,
`claude_cfg/switch_leftovers.py:61-67`) is False because the switch wrote no encrypted
version, and `_remove` ends in
(`claude_cfg/folder_switch_guard.py:149-150`):

```
elif path.is_file() or path.is_symlink():
    path.unlink()
```

`is_symlink()` is True for the dangling link, so it is unlinked.

The id file is watched with the same call (`claude_cfg/history_folder_manager.py:157`,
`claude_cfg/switch_leftovers.py:46-47`), so the same `exists()` test applies to a
dangling symlink there. Not traced further: the id file is written through
`write_private_bytes`, which replaces whatever is at the path.

No test covers it: a search of `tests/test_folder_switch*.py` for `symlink` finds
nothing, and the cleanup tests watch plain files.

## Why it matters

Low. It needs a dangling symlink at the exact key file path and a switch that fails
with encryption on. The loss is small and visible: the symlink is only a pointer, the
target (if it comes back, say a drive that is mounted later) is untouched, and the
user can recreate the link. What is wrong is the order of events and the message: the
tool says it left the file as it is and then removes it, and a user who keeps the key
behind a link on removable storage could be surprised by the missing link.

A link that points at a file that exists is not affected: `exists()` is True, the
entry is recorded as existing, and the cleanup skips it.

## Scope to decide

- Decide "existed before" with `os.path.lexists` (or `os.lstat`) in the guard, so a dangling link counts as something that was there and is never removed.
- OR have the key setup refuse early, before any watch, when the key path is a symlink that does not resolve, with a message that names the link.
- OR leave as is, and accept that a dangling link at that path is removed by a failed switch.

No code change made by this ticket. It is an observation on the record.
