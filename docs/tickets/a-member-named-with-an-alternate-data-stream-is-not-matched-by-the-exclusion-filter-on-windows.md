# On Windows a snapshot member named with an alternate data stream, such as `.credentials.json::$DATA`, is not matched by the exclusion filter by name

Status: CLOSED (2026-11-30), fixed on the integration branch in 7136981 (see the note below), never run on Windows · Priority: LOW · Type: unverified, Windows only · Cost: none

> Closed 2026-11-30: fixed on the integration branch in 7136981 (fix: close the
> second review of the restore fixes: redirects in prose, undo that cannot
> finish, Windows names and deletes through symlinks), test
> `tests/test_windows_member_names.py:35`
> (`test_a_name_windows_cannot_hold_is_refused_with_the_windows_split`, with
> `.credentials.json::$DATA`, `history.jsonl::$DATA` and `x.md:stream` among its
> inputs at `:19-22`). Hash as of the integration branch, before the merge to
> `feat/hardening-and-coverage`.
> What the code does at 8d676c0: the second option under Scope to decide was
> taken, and wider than asked. With the Windows split, `check_member_name`
> refuses a `:` anywhere in a name (`claude_cfg/snapshot_names.py:67-68`:
> `if windows and (":" in name or any(is_windows_device_name(part) ...`), so the
> name never reaches the exclusion filter or the writer. The delete gate refuses
> the same names (`tests/test_windows_member_names.py:50-54`), and the same
> names stay legal with the posix split (`:40-42`).
> Never run on Windows: the tests pass `windows=True` as an argument on any
> system, so they show the rule, not what NTFS does. The question of what
> `Path.resolve()` returns for a stream name on Windows is no longer needed
> for the answer, because the name is refused before that step. The cost of
> the refusal is a whole version that cannot be opened on Windows if it holds
> such a name, which is the new ticket
> `a-version-holding-one-name-windows-cannot-hold-is-refused-as-a-whole-on-windows.md`.

> Noticed on 2026-11-29 by the independent review of commit `8a60a38` (reviewer: Fable 5.2,
> read-only), and checked against the code here. The reviewer did not run it on Windows, and nor did
> anyone since. Not fixed in 0.3.0. Lines are as of commit `b58ba24`.
> Different from `windows-short-names-not-checked-against-the-exclusion-filter.md`, which is about a
> second name for a folder or file (the 8.3 short name such as `PROJEC~1`, so a different spelling of
> the directory part). This one is about a suffix on the same name (`:stream` or `::$DATA` after
> `.credentials.json`), which NTFS treats as the file's main data. Both ask the same question, whether the
> real destination is checked after Windows has resolved it; neither is covered by the other's fix.

## Symptom

The exclusion filter matches the last component of a member's path against a list of names
(`.credentials.json`, `.claude.json` and others). A member named `.credentials.json::$DATA` is a
different string, so the match by name fails. On NTFS, `name::$DATA` names the same file's default data
stream, so a write to it would land on the login file. Whether the restore refuses it depends on whether
Windows path resolution drops the stream name before the second exclusion check, which was not verified.

## Evidence

Reasoned from the code, not run on Windows.

The by-name match, `claude_cfg/exclusion_filter.py:36` and `:56-61`:

```
EXCLUDED_NAMES = frozenset({".credentials.json", ".ds_store", "thumbs.db", ".claude.json"})
...
return name in EXCLUDED_NAMES or name.endswith(".log") or name.startswith(EXCLUDED_NAME_PREFIXES)
```

`path_identity` strips trailing dots and spaces and folds case (`claude_cfg/path_identity.py:19-31`) but does
nothing with a colon, so `.credentials.json::$DATA` becomes `.credentials.json::$data`, which is not in the set.

`check_member_name` refuses a name whose second character is a colon (a drive letter) and nothing else
about colons (`claude_cfg/snapshot_names.py:46-47`), so this name is accepted when the zip is read.

What remains is the check on the resolved destination, `claude_cfg/restore_writer.py:163-179`:

```
destination = (target_dir / relative_path).resolve()
...
if is_excluded(destination.relative_to(base).as_posix()):
    raise UnsafeSnapshotEntryError(...)
```

If `Path.resolve()` on Windows returns `...\.credentials.json` for a path ending in `::$DATA`, the check
catches it. If it returns the path with the stream suffix, it does not. The same question applies to
`TargetFolderInspector.excluded_destination` (`claude_cfg/target_folder.py:84-94`) and to
`SafeDeleter.may_delete` (`claude_cfg/restore_writer.py:56-65`), which compares names and resolves only
for the folder check. No test or code mentions alternate data streams (a search of `tests` and `claude_cfg`
for `alternate data`, `$DATA` and `NTFS` finds nothing).

## Why it matters

It needs someone who can write a version into the user's history folder or backend, and such a person
can already plant a hook in `settings.json`, so the added power is small, the same argument as the
short-name ticket. What it could do beyond that is overwrite `.credentials.json`, the Claude login file,
which the filter exists to protect. Nothing is known to be broken: the outcome depends on a Windows behaviour
that has not been checked, and the plugin has not been run on Windows
(`plugin-launcher-untested-on-windows-and-linux.md`).

## Scope to decide

- Add one test to the Windows runner: restore a member named `.credentials.json::$DATA` (and `.credentials.json:x`) into a scratch folder and assert that it is refused and that no file is created.
- OR refuse any member name that contains a colon, on Windows, in `check_member_name`.
- OR accept it, given the short-name ticket's reasoning.

No code change made by this ticket. It is an observation on the record.
