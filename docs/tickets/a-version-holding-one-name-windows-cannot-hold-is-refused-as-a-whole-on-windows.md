# On Windows a version that holds one name Windows cannot hold, such as `x.md:stream` or `aux.md`, is refused as a whole, so nothing in it can be restored there

Status: OPEN · Priority: MEDIUM · Type: gap, Windows only, reasoned from the code and not run on Windows · Cost: none

> Noticed on 2026-11-30 during the second fix round and its checks (reviewers:
> Fable 5.2, read-only; implementers: Opus 5.5), not fixed in 0.3.0. Lines are
> as of commit `8d676c0`. Created by the fix that closed
> `a-member-named-with-an-alternate-data-stream-is-not-matched-by-the-exclusion-filter-on-windows.md`:
> that fix made the names refused, and this ticket is about what the refusal costs.
> Same shape as, different cause from,
> `version-with-a-backslash-in-a-file-name-cannot-be-opened-on-windows.md`: that
> one is a name that splits into an empty or `.` part on Windows (a backslash),
> this one is a name Windows cannot hold even though it splits cleanly (a `:`, or
> a device name). Both end in a whole version refused on Windows because of one
> member, and one decision about hold-back could answer both.

## Symptom

On macOS and Linux a file name may hold a `:` (`commands/note:v2.md`) or be named
like a Windows device (`commands/aux.md`, `con.md`, `nul.txt`, `com1.json`). Save
stores such a name as is. On Windows, `check_member_name` refuses the name, and it
runs on every member while the zip is read, so the whole version is refused: the
restore, its preview and an exact restore all stop with
`Refusing zip entry Windows cannot hold: ...`, although every other member of the
version could be written there. No file in that version, and no later version
that still holds the name, can be restored on that computer.

## Evidence

Reasoned from the code, not run on Windows.

The rule, `claude_cfg/snapshot_names.py:67-68`:

```
if windows and (":" in name or any(is_windows_device_name(part) for part in parts)):
    raise UnsafeSnapshotEntryError(f"Refusing zip entry Windows cannot hold: {name!r}")
```

The device names it covers are listed at `claude_cfg/snapshot_names.py:16-25`, and
`is_windows_device_name` (`:71-76`) matches the part before the first dot, so `aux.md`
and `NUL .txt` count.

It runs for every member while the zip is read, `claude_cfg/snapshot_contents.py:30-46`,
the call at `:40`:

```
for entry in archive.infolist():
    ...
    check_member_name(name)
```

`SnapshotContents.from_zip` is called from one place, `prepare_pull`
(`claude_cfg/pull_manager.py:106`), which every restore goes through, so the error
is raised before a plan exists and before a preview is shown. It is raised again at
write time (`claude_cfg/restore_writer.py:225`, `resolve_inside`) and in the delete
gate (`claude_cfg/restore_writer.py:74`, `may_delete`).

The tests pin the refusal and the names that stay legal elsewhere:
`tests/test_windows_member_names.py:35` (refused with the Windows split),
`:41` (the same names accepted with the posix split), `:51` (the delete gate).
No test restores a version that holds one such name together with ordinary files.

A rule for one member at a time already exists. The restore planner holds a
member back with a reason, `plan.left_untouched[member_name] = reason`
(`claude_cfg/restore_plan.py:120`, reasons from
`claude_cfg/restore_member_policy.py`), and the preview and the result print it,
for example `left untouched, this computer's tracked list does not include it`
(`claude_cfg/restore_member_policy.py:49`).

## Why it matters

A person who uses a Mac or Linux machine and a Windows PC, and once saved a file
named `aux.md` or `note:v2.md` in a tracked folder, cannot restore any version
holding it on the PC, and the message says which name but offers no way on. Rare
in practice, and the safe outcome (nothing is written) is the one the fix chose on
purpose, because a `:` can name a hidden stream of another file. The cost is only
that the refusal is wider than the risk: the name that cannot exist on Windows is
one member, and the rest of the version is ordinary.

## Scope to decide

- Hold such members back one by one: do not raise in `from_zip` for a name Windows cannot hold, leave the member out of the plan with the reason "left untouched, Windows cannot hold this name", and restore the rest. Keep the hard refusal in the delete gate (`may_delete`) and in the writer (`resolve_inside`), so a name that slips past the planner still cannot be written or deleted.
- OR leave as is, and say in the refusal how to go on (restore on a Mac or Linux machine, or remove the file from the tracked folder and save again).
- Whichever is chosen, decide the backslash ticket's case in the same change, since it asks the same question.

No code change made by this ticket. It is an observation on the record.
