# `folder use` stops on a single damaged version in the current history, and offers no way to skip it

Status: OPEN · Priority: MEDIUM · Type: defect, read only · Cost: none

> Reported 2026-11-29 by an implementer as a one-line note. Evidence below was
> gathered by reading the code at commit `842dbdb`; nothing was run against the
> real home. Related by area: `last-fix-passes-not-independently-reviewed.md`.
> The skill `skills/setup/SKILL.md:68` already explains `--no-copy` for the
> "chosen folder is missing" case of `use-default`; nothing covers this case.

## Symptom

`config-history folder use FOLDER ...` copies every version of the current history
into the new folder before it switches. If one of those versions is damaged (a
0-byte file, or an encrypted file cut short), the copy stops at that version and
the whole switch is refused with "Nothing was switched". The command has no option
to leave that version behind, so the user cannot move to the new folder until the
damaged file is removed by hand.

## Evidence

The path, from the command to the error:

```
claude_cfg/cli/folder_commands.py:118   build_folder_manager().use_folder(folder, choice, replace_backend)
claude_cfg/history_folder_manager.py:83 report = self._copy_into(current, settings.computer_folder, prepared, create_missing=False)
claude_cfg/history_folder_manager.py:165 return HistoryCopyManager(...).copy_all()
claude_cfg/history_copy.py:75           copied_entries.append(self._copy_one(entry))
claude_cfg/history_copy.py:117-122      def _read_source ... except ClaudeCfgError as error:
                                            raise HistoryCopyError(
                                                f"Version {entry.snapshot_id} could not be read from the current history: "
                                                f"{error} Nothing was switched."
                                            ) from None
claude_cfg/snapshot_store.py:127        require_whole_file(entry.snapshot_id, blob)   (inside SnapshotStore.fetch)
claude_cfg/damaged_snapshot.py:50       raise SnapshotDamagedError(damaged_message(snapshot_id))
```

`SnapshotDamagedError` and `HistoryCopyError` both subclass `ClaudeCfgError`
(`claude_cfg/errors.py:129` and `:133`), so the damage is caught by the broad
`except ClaudeCfgError` and re-raised as one hard stop.

The user sees (from `claude_cfg/damaged_snapshot.py:21-27` wrapped by
`history_copy.py:120-121`):

```
Version N could not be read from the current history: Version N's file is not fully downloaded on this computer, or it is damaged. If the history is in a synced folder, make that folder available offline in your sync app, then try again. Nothing was switched.
```

The advice about a synced folder does not fit here. The source of `folder use` is
this computer's current history, which is the default local folder
(`claude_cfg/cli/folder_commands.py:63-64` builds the source store from the saved config)
unless the user already chose a folder. The message does not name the file either.

Options on the two commands (`claude_cfg/cli/folder_commands.py:107-134`):

- `folder use`: `--encrypt`, `--no-encrypt`, `--key-file`, `--replace-backend`. No skip option.
- `folder use-default`: the same plus `--no-copy`, which skips the copy for all versions, not for one.

Test coverage: `tests/test_history_copy.py:90-95` (`test_unreadable_source_version_stops_the_copy`)
makes the source version unreadable by hiding the key of an encrypted history, not by
damaging a file. No test in `tests/test_damaged_versions.py` or `tests/test_folder_use.py`
runs `folder use` over a damaged version. `grep -n -i "copy\|folder" tests/test_damaged_versions.py`
finds nothing.

Narrower than the one-line report implies: only a file that `require_whole_file`
rejects (empty, or an encrypted envelope cut short) stops the copy. A plain zip cut
short passes that check, because `require_readable_zip` runs only in
`claude_cfg/pull_manager.py:19`, so `use` would copy it as it is and the read-back
comparison (`history_copy.py:139-151`) would match. That second case is read from the
code, not run.

## Why it matters

A user who wants to move their history to a synced folder is blocked by one bad file
in the old history, with advice that points at the wrong place. The only way out is to
find and delete or repair the file by hand, and the message does not say which one.
Nothing is lost: the check runs before anything is switched.

## Scope to decide

- Add an option such as `--skip-damaged` that copies every readable version, lists the
  skipped ones, and records that they stayed behind.
- OR keep the hard stop, but name the file and give advice that fits a local history
  (and say that `--no-copy` is not available for `use`).
- OR offer `--no-copy` on `folder use` as well, as `use-default` has it.
- Decide whether a plain zip cut short should also be caught at copy time.

No code change made by this ticket. It is an observation on the record.
