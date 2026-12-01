# A top-level name such as `c:notes` is saved into a version on macOS and Linux, and the version then cannot be opened, because reading refuses it as a Windows drive form

Status: OPEN · Priority: LOW · Type: gap, reasoned from the code and not reproduced · Cost: none

> Reported by the final check reviewer (Fable 5.2, read-only) on 2026-11-30 and
> filed on 2026-12-01 after reading the code. Lines are as of commit `1ffcba0`. The
> skip in the save path and the refusal on reading are confirmed from the code in this
> pass; the route that gets such a name into a version is the one found below, reasoned
> and not run. Same ending, different cause, as
> `a-version-holding-one-name-windows-cannot-hold-is-refused-as-a-whole-on-windows.md`
> and `version-with-a-backslash-in-a-file-name-cannot-be-opened-on-windows.md`: a whole
> version refused because of one member. Commit `1ffcba0` made save skip the names
> Windows cannot hold, on Windows only; this name is refused on every platform and is
> not covered by that skip.

## Symptom

On macOS and Linux a file named `c:notes` directly in `~/.claude` (or any name whose
second character is `:`, such as `x:foo`, and so also files inside a folder named that
way) is a legal name. If it is saved into a version, reading that version fails on the
same computer: `restore`, its preview and `diff` of it stop with
`Refusing unsafe zip entry: 'c:notes'`, because the member name looks like a Windows
drive form. No file in that version can be restored, although only one member is the
problem. Save raised nothing and did not mention the name.

## Evidence

Reasoned from the code, not reproduced.

Reading refuses the name on every platform. `check_member_name`,
`claude_cfg/snapshot_names.py:76-77`:

```
if len(name) > 1 and name[1] == ":":
    raise UnsafeSnapshotEntryError(f"Refusing unsafe zip entry: {name!r}")
```

This line is not under the `windows` flag (the Windows-only rules start at `:80`), and
the call runs on every member while the zip is read, `claude_cfg/snapshot_contents.py:40`
(`SnapshotContents.from_zip`), which `prepare_pull` calls
(`claude_cfg/pull_manager.py:106`). One refused member raises for the whole version.

The skip that `1ffcba0` added does not apply off Windows,
`claude_cfg/tracked_files.py:108-113` (`list_tracked_files`):

```
windows = running_on_windows() if windows is None else windows
return [relative for relative in _files_under_roots(tracked, claude_dir)
        if not (windows and windows_cannot_hold(relative))]
```

On macOS and Linux `windows` is False, so no name is skipped. `create_zip` takes its file
list from this function (`claude_cfg/snapshot.py:76`) and does not call
`check_member_name` itself, so nothing refuses `c:notes` at save. Even on Windows the
skip is not the answer for this name: `windows_cannot_hold` (`claude_cfg/snapshot_names.py:84-89`)
would match it (it holds a `:`), but a file called `c:notes` cannot exist on Windows
in the first place.

The route into a version. A tracked entry spelled `c:notes` is dropped:
`normalize_root` refuses a drive form, `claude_cfg/tracked_files.py:42`
(`re.match(r"^[A-Za-z]:", cleaned)`), so a plain `c:notes` in the tracked list never
becomes a root. The check looks at the entry before a leading `./` is removed
(`:44`, `PurePosixPath(cleaned).parts` with `.` parts dropped), so `./c:notes` passes it
and becomes the root `c:notes`. `_files_under_roots` then lists the file
(`claude_cfg/tracked_files.py:127-135`) and the zip stores it as `c:notes`. A root
that is a folder with such a name (`./c:dir`) gives members `c:dir/...`, refused the same
way. The reference reader cannot add such a name: its path pattern takes only
`[\w./\\-]`, so a `:` ends the capture (`claude_cfg/file_references.py:201`). Other
spellings of a tracked entry that pass the check were not looked for.

No test covers it: `tests/test_restore_safety.py:94` pins that `normalize_root("C:/Windows")`
is None, and `tests/test_windows_names_on_save.py` runs the Windows rules with
`windows=True` only. A search of the tests for a member named `c:` with the posix split
finds none.

## Why it matters

Low. The name needs a hand-edited tracked entry in an unusual spelling and a file in
`~/.claude` with a second-character colon, which is rare. But the cost, when it happens,
is the same as for the Windows names: the version is saved without a word and cannot be
opened later, which is the moment a restore is needed, and save keeps making such
versions until the file is moved. Nothing is lost: the other files are in the zip and
can be read by hand.

## Scope to decide

- Make the save path refuse or skip a name that `check_member_name` would refuse, on every platform, and say so in the save output the way the Windows skip does (`not_saved`), so a version is never made that cannot be opened.
- OR close the route: have `normalize_root` check for the drive form after the leading `./` is removed, so `./c:notes` is dropped like `c:notes`; this leaves a name that reaches a version some other way.
- OR leave as is, and rely on the rarity.

No code change made by this ticket. It is an observation on the record.
