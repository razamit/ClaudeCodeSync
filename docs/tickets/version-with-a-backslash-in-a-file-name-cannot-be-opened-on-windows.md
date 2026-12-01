# A version saved on macOS or Linux that holds a file name with a backslash is refused whole on Windows

Status: OPEN · Priority: LOW · Type: defect, platform limit, read only · Cost: none

> Reported 2026-11-29 by an implementer as: a snapshot made on macOS holding a file
> name with a backslash cannot be opened on Windows. Evidence below was gathered by
> reading the code at commit `842dbdb` and the existing tests; not run on Windows.
> Related: `plugin-launcher-untested-on-windows-and-linux.md` (Windows is not yet run).
> The reverse case (same-system save and restore) was fixed in 0.3.0 and is tested.

## Symptom

On macOS and Linux a file name may hold a backslash (`commands/note\`, `commands/a\b.md`).
Save stores such a name in the zip as is. On Windows the same name is split on `\` as well
as `/`, so a version holding it may be refused as a whole, and every version that holds the
file is then unreadable on that Windows machine (list, diff and restore all open the zip).
A name that does not produce an empty or `.` part is not refused, but it lands somewhere
else: `commands/a\b.md` is written as `commands/a/b.md`.

## Evidence

The split, `claude_cfg/snapshot.py:51-59`:

```
def member_name_parts(name: str, windows: Optional[bool] = None) -> list[str]:
    ...
    windows = os.name == "nt" if windows is None else windows
    return re.split(r"[/\\]", name) if windows else name.split("/")
```

The refusal, `claude_cfg/snapshot.py:75-81`:

```
    parts = member_name_parts(name, windows)
    if parts[0] == "" or ".." in parts:
        raise UnsafeSnapshotEntryError(f"Refusing unsafe zip entry: {name!r}")
    ...
    if any(part in ("", ".") for part in parts):
        raise UnsafeSnapshotEntryError(f"Refusing zip entry not in normal form: {name!r}")
```

On Windows `commands/note\` splits to `['commands', 'note', '']`, which has an empty part, so the
message is `Refusing zip entry not in normal form: 'commands/note\\'`.

The refusal covers the whole version, because every member is checked while the zip is read,
`claude_cfg/snapshot_contents.py:35-40`:

```
            for entry in archive.infolist():
                ...
                check_member_name(name)
```

and again at write time, `claude_cfg/restore_writer.py:156` (`check_member_name(relative_path)`).

The tests say this is deliberate and cover only the refused names and only
`windows=True` by argument, `tests/test_awkward_file_names.py:61-64`:

```
@pytest.mark.parametrize("member_name", ["commands/note\\", "commands\\.\\x", "a\\..\\b"])
def test_backslash_still_separates_on_windows(member_name):
    with pytest.raises(UnsafeSnapshotEntryError):
        snap.check_member_name(member_name, windows=True)
```

The file is skipped on Windows (`pytestmark`, `reason="Windows cannot hold a backslash in a file name"`,
line 23-25), so the Windows behaviour is never exercised for real. No test covers
`a\b.md` on Windows or says what should happen to the version.

Windows cannot create a file with a backslash in its name, so those files cannot be restored
there under any rule; the open question is only how the rest of the version is handled.

## Why it matters

A user who works on a Mac and a Windows PC and once saved a file with an odd name in a tracked
folder cannot restore any version that holds it on the PC, with an error that names the file but
not the way out. Rare in practice. The nested-path case (`a\b.md` written as `a/b.md`) is quieter
and puts a file where the saver did not intend.

## Scope to decide

- On Windows, skip a member whose name cannot exist there, say so in the preview and the result, and restore the rest.
- OR keep refusing the version, but name the member and the way out (remove the file, or restore on a Mac or Linux machine).
- OR stop saving such names on macOS and Linux, with a message at save time.
- Decide what a name like `a\b.md` should do on Windows (skip, or write as `a/b.md`).

No code change made by this ticket. It is an observation on the record.
