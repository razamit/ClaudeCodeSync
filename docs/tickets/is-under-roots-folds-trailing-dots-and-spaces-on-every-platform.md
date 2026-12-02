# `is_under_roots` folds case and trailing dots and spaces on every platform, so on macOS the delete gate accepts `commands. /x.md` for the root `commands`, although `commands. ` is a different folder there

Status: OPEN · Priority: LOW · Type: gap, not reachable through today's callers, reasoned from the code and not run · Cost: none

> Noticed on 2026-11-30 during the second fix round and its checks (reviewers:
> Fable 5.2, read-only; implementers: Opus 5.5), not fixed in 0.3.0. Lines are
> as of commit `8d676c0`. The fold is deliberate for the exclusion filter, where
> folding too much is the safe direction (`claude_cfg/path_identity.py:1-12`);
> this ticket is about using the same fold for a check that allows an action.
> Related:
> `folder-containment-checks-do-not-fold-unicode-normalisation-forms.md` (another
> check that compares paths by their folded form) and
> `windows-short-names-not-checked-against-the-exclusion-filter.md`.

## Symptom

`SafeDeleter.may_delete` decides whether a path lies under a tracked root with
`is_under_roots`. That compares `path_identity` forms, which fold Unicode
normalisation and case, and strip trailing dots and spaces from every component,
on every platform. On Windows that is right. On macOS and Linux a folder named
`commands. ` (with a dot and a space) is a different folder from `commands`, yet
`may_delete("commands. /x.md")` passes the root check for the root `commands`, and
the delete goes ahead if the file exists. The gate says yes to a folder that is not
under the root.

## Evidence

Reasoned from the code, not run.

The fold, `claude_cfg/path_identity.py:17-30`:

```
composed = unicodedata.normalize("NFC", relative_path)
return "/".join(_component_identity(part) for part in composed.split("/"))
...
return component.rstrip(". ").casefold()
```

The root check, `claude_cfg/tracked_files.py:73-78`:

```
identity = path_identity(relative_path)
return any(
    identity == root_identity or identity.startswith(root_identity + "/")
    for root_identity in (path_identity(root) for root in roots)
)
```

`path_identity("commands. /x.md")` is `commands/x.md`, so it starts with `commands/`.
The gate, `claude_cfg/restore_writer.py:73-84`: `check_member_name` accepts the name (no
empty, `.` or `..` part), the exclusion filter does not exclude it, `is_under_roots`
accepts it, the resolved path is inside the Claude folder, and `landing_refusal`
finds nothing, so `may_delete` returns `path.is_file() or path.is_symlink()`.

Not reachable through today's callers. `SafeDeleter` has two callers:

- The exact restore, `claude_cfg/restore_writer.py:178-180`, deletes `plan.to_delete`,
  which is `plan.only_local` (`claude_cfg/restore_plan.py:128`): the files found by walking
  the tracked roots on disk (`claude_cfg/restore_plan.py:233-244`, `list_tracked_files`,
  `claude_cfg/tracked_files.py:93-105`). The walk starts at `claude_dir / root` with the
  root spelled as configured, so a sibling folder `commands. ` is never walked and never
  named.
- Undo, `claude_cfg/undo_files.py:73-75`, deletes `manifest.created`: names the restore
  itself wrote, with each one also passed as a root. A file the restore created is a file
  the restore may remove again, so the answer is right for it whatever the folding says.

`remove_empty_folders` (`claude_cfg/restore_writer.py:122-134`) uses the same fold, but only
on the parents of a file the gate just allowed. The tests use Windows-style names with
`windows=True` (`tests/test_windows_member_names.py:51`); none puts a trailing dot or space
on a folder under a root on a posix system.

A related use of the same fold, in the restore planner rather than the gate:
`RestoreMemberPolicy.skip_reason` (`claude_cfg/restore_member_policy.py:80`) also calls
`is_under_roots`, so on macOS a member `commands. /x.md` from a hand-made zip would be
read as inside the root `commands` and written to the folder `commands. `. Reasoned, not
run. It stays inside the Claude folder and past the exclusion filter, so it is an untidy
file, not an escape.

## Why it matters

Nothing is wrong today, because no caller can hand the gate such a name. The risk is a
future caller that passes a name it did not get from a disk walk or from its own writes
(a delete list read from a file, a new command), and trusts the gate's yes. The gate is
the one place that decides what may be deleted, so its yes should mean "this is under a
root on this system", which it does not for these names.

## Scope to decide

- Compare roots exactly on macOS and Linux, and fold trailing dots and spaces only on Windows (a `windows` argument to `is_under_roots`, defaulting like `member_name_parts`), keeping the broad fold for the exclusion filter, where it is the safe side.
- OR keep the broad fold and add a test and a comment in `SafeDeleter` saying the gate is only called with names from a disk walk or from the restore's own writes.
- OR leave, since no caller reaches it.

No code change made by this ticket. It is an observation on the record.
