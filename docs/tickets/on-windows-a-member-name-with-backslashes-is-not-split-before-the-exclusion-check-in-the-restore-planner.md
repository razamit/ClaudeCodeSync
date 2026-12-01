# On Windows a member name written with backslashes is not split before the exclusion check in `RestorePlanner`, and `remove_empty_folders` splits on `/` only

Status: OPEN · Priority: LOW · Type: gap, Windows only, reasoned from the code and not run on Windows · Cost: none

> Noticed on 2026-11-29 during the fixes that followed the independent review of
> the setup feature, reported by an implementer and checked against the code here.
> Reasoned from the code; nothing was run, on Windows or elsewhere. Not fixed in 0.3.0.
> Lines are as of commit `b58ba24`. Related, not the same: `version-with-a-backslash-in-a-file-name-cannot-be-opened-on-windows.md`
> (a name from macOS or Linux that Windows refuses; this ticket is about a name Windows would accept
> and split), and `windows-short-names-not-checked-against-the-exclusion-filter.md` (another
> spelling that may pass the same filter). The member-name rules are decision rows 26 and 27.

## Symptom

On Windows `\` separates folders. A member name such as `plugins\x\y` is checked against the exclusion
filter as one component, so the filter does not see `plugins/` and does not exclude it. The restore
planner makes that check on the raw name, in `_restorable_members`. When a `RestoreMemberPolicy` is set,
the policy splits the name first and covers the case. A planner built without a policy does not.
Separately, `remove_empty_folders` finds the parent folder by splitting on `/` only, so on Windows it
does not remove the folders a deleted file leaves empty.

## Evidence

Reasoned from the code, not run on Windows.

The planner checks the raw name, `claude_cfg/restore_plan.py:147-151`:

```
members = {
    name: stored
    for name, stored in contents.stored_files.items()
    if not is_excluded(name)
}
```

`is_excluded` splits only on `/` (`claude_cfg/exclusion_filter.py:73-74`, `path_identity(...).split("/")`), so
`plugins\x\y` is one part that is not `plugins`, and the allowlist check for `plugins/` does not apply.
Other code splits through `platform_relative_path` first
(`claude_cfg/snapshot_names.py:24-27`; for example `claude_cfg/restore_writer.py:59`, `SafeDeleter.may_delete`,
and `claude_cfg/restore_member_policy.py:79`). The policy runs for each member after this step
(`claude_cfg/restore_plan.py:131-139`, `_skip_reason`) and only when one was given
(`claude_cfg/restore_plan.py:137-138`: `if self._member_policy is None: return None`).

Which callers build a planner without a policy:

- Production: none. Both places that build one pass a policy, `claude_cfg/core.py:180-182` (`prepare_pull`)
  and `claude_cfg/core.py:213-215` (`prepare_pull_from_other`); `claude_cfg/pull_manager.py:80` takes the
  planner as an argument and builds none.
- Tests: `tests/test_restore_plan.py:21`, `tests/test_restore_volatile_values.py:153`,
  `tests/test_partial_restore.py:172`, `tests/test_mcp_capture_plan.py:117` and
  `tests/test_plugins_folder.py:84`.

Two later layers also run for a name the planner let through, and both resolve the path before
the exclusion test, so on Windows (where `pathlib` reads `\` as a separator) they should catch it:
`TargetFolderInspector.excluded_destination` (`claude_cfg/target_folder.py:84-94`, called from
`claude_cfg/restore_plan.py:183-188`) and `resolve_inside` (`claude_cfg/restore_writer.py:163-179`,
whose check at line 175 runs on `destination.relative_to(base).as_posix()`, not on the raw name).
So the description in the report that `resolve_inside` calls `is_excluded` on the raw name does not match
the code; only `_restorable_members` does. This is also reasoned, not run on Windows.

`remove_empty_folders`, `claude_cfg/restore_writer.py:75-83`:

```
parent = relative_path.rsplit("/", 1)[0] if "/" in relative_path else ""
```

For a name with only backslashes the parent is empty and the loop does nothing, so emptied folders stay.
The names it receives come from `plan.to_delete` and from undo's `manifest.created`
(`claude_cfg/undo_manager.py:261-264`).

## Why it matters

Small. In production the member policy is always set, and two more layers resolve the real destination
before anything is written, so a restore should still refuse to write into an excluded folder. The effect
of the gap on Windows would be that such a member is listed in the plan with a "leads to ..." reason instead
of being dropped quietly, or that a restore stops on `UnsafeSnapshotEntryError` at write time. The
`remove_empty_folders` gap leaves empty folders behind, like `undo-leaves-an-emptied-folder-behind.md`.
The plugin has never run on Windows (`plugin-launcher-untested-on-windows-and-linux.md`).

## Scope to decide

- Check `is_excluded(platform_relative_path(name))` in `_restorable_members`, and split with `member_name_parts` in `remove_empty_folders`.
- OR make the planner require a policy (no default of `None`), so the Windows-aware split in the policy always runs.
- OR accept it and add one Windows-runner test with a backslash member name for each place.

No code change made by this ticket. It is an observation on the record.
