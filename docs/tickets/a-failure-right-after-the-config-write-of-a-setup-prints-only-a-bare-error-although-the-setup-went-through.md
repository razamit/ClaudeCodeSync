# A failure right after the config write of a setup prints only a bare error, although the setup went through

Status: OPEN · Priority: LOW · Type: misleading output · Cost: small

> Found by the last independent check of decision row 38 (2026-12-02). Same
> harm as row 38 point 3 (an interrupted save hid the setup report), in a
> different window. Related:
> `a-crash-between-the-config-write-and-the-new-computer-id-leaves-saving-refused-and-an-orphan-subfolder.md`.

## Symptom

In a setup from nothing, `bound_ids.commit()` in
`claude_cfg/machine_bound_folder_switch.py` (lines 46 to 54), and the
`rebind_if_copied()` call in `use_default`, run after the config is written,
outside `moved_aside_for_setup`, and before the switch report is printed.
When one of them raises, the command prints only the bare error and exits 1.
The user reads "setup failed", but the config is written, a new key file
exists when `--encrypt` was chosen, and the earlier versions are already in a
`history-earlier-*` folder. Nothing says where they went or where the key
file is, and no version is saved at setup.

## Evidence

Reproduced by the reviewer by injecting `OSError(28)` into
`MachineBoundIdStore.commit` during `folder use D --encrypt` from nothing
over 2 earlier versions. Output, in full:

```
OSError: [Errno 28] No space left on device
```

Exit code 1. Afterwards `config.json`, the new `history-folder.key` and
`history-earlier-<stamp>` all existed. Not seen in the wild: it needs the
computer id or fingerprint write to fail just after the config write.

## Why it matters

With `--encrypt`, the path of the new key file and the advice to keep a copy
are the one thing the user must not miss, and here they are never shown. The
next session saves into the new history with that key.

## Scope to decide

- Print the switch report as soon as the config is written, before the id
  commit, and report a failed commit as its own line.
- OR bring the id commit inside the guarded part of the switch, so a failure
  there undoes the setup (config, key file, moved folder) like any other.
