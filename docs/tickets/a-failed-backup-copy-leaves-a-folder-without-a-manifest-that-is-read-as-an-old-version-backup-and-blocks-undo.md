# A backup folder is made before its manifest, so a failed copy leaves a stray folder that is read as a claude-cfg 0.2 backup and blocks undo of earlier restores

Status: OPEN · Priority: LOW · Type: defect, reproduced · Cost: none

> Found by the independent check (Fable 5.2, read-only, scratch copy) of commit
> `1ffcba0` on 2026-12-01 and not fixed in 0.3.0, by the rule that medium or
> higher is fixed and low gets a ticket. It is older than `1ffcba0`: the `create`
> method is unchanged by it. Lines are as of `1ffcba0`. Related:
> `a-restore-that-cannot-write-one-file-stops-half-way-and-the-backup-still-lists-the-files-it-never-wrote.md`
> (a backup that exists and is wrong, where this one is a backup folder that should
> not exist).

## Symptom

`BackupManager.create` makes the new backup folder first, copies the files into it,
and writes the manifest last. If a copy raises, the folder stays with no manifest.
`list_backups` reads a folder without a manifest as a backup from claude-cfg 0.2, and
undo refuses with `LegacyBackupError`. The stray folder is the newest, so it is the
one undo looks at, and no earlier restore can be undone until the user removes the
folder by hand. The message blames an old version of the tool, which is not what
happened.

## Evidence

Reproduced by the independent check of 2026-12-01. Nothing was run on Windows. Scratch
test (may be cleared by a reboot, so the steps and output are written out here):
`/private/tmp/claude-501/-Users-amitraz-Projects-Utilities-claude-cfg/6391ecb7-e87f-4b8f-8a4d-2bcd22394cc6/scratchpad/check-u1u2/tree/tests/test_check_extra.py::test_stray_backup_folder_blocks_undo_of_the_earlier_restore`.

Steps: one good restore. Then a second restore prepared with `--exact`, and a file
planned for deletion is removed between the plan and the apply. `apply_pull` raises
`FileNotFoundError` and nothing is written. Then:

```
backups: [('20261201T135552Z-2', False), ('20261201T135552Z', True)]
undo {} RAISED LegacyBackupError
undo {'earlier': True} RAISED LegacyBackupError
undo {'force': True} RAISED LegacyBackupError
```

The second field is whether the folder has a manifest. The newer folder, `-2`, has
none.

Code, `claude_cfg/backup_manager.py:167-200` (`create`): `folder = self._new_folder()`
at line 180, the copy loop over `plan.to_overwrite + plan.to_delete` after it, and
`self.save_manifest(BackupRecord(folder, manifest))` at line 200. Nothing removes
`folder` when the loop raises.

## Why it matters

Low. It needs a file to disappear or become unreadable between the plan and the
apply. But the effect is lasting: every undo, with `--earlier` and `--force` as well,
fails until the stray folder is deleted by hand, and the message points the user at
the wrong cause. Nothing is lost; the earlier backups are intact.

## Scope to decide

The reviewer's smallest fix, as an option:

- Remove the new folder when `create` raises before `save_manifest`.
- OR write the manifest first (or build the folder under a temporary name and rename it when complete) so a folder without a manifest cannot exist.
- OR make `list_backups` and the undo message tell a folder with no manifest apart from a real 0.2 backup.

No code change made by this ticket. It is an observation on the record.
