# After a pull, the sync state records every member of the snapshot, including files that were excluded or left untouched

Status: OPEN · Priority: LOW · Type: defect, read only · Cost: none

> Update 2026-11-30: the line references in the update note of 2026-11-29 below
> were checked at 8d676c0. The code they name has not changed, but some
> numbers moved. Current: `claude_cfg/pull_manager.py:155-164`
> (`_record_sync_state`, with `prepared.contents.file_hashes()` at `:160`, still
> passed with no regard to what the restore wrote); `claude_cfg/sync_status.py:146-150`
> (unchanged); `claude_cfg/autosave_setup.py:42-47` (the "never by `status`"
> sentence is at `:45-46`); `tests/test_restore_held_back_members.py:136` and
> `:145` (the two `detect_local_changes` calls, were 130 and 139). The test gap
> stands: that file still never calls `status`.

> Found 2026-11-29 by the independent review of the 0.3.0 fix passes (reviewer:
> Fable 5.2, read-only, scratch folders only). See the progress entry of
> 2026-11-29 (independent review and fix pass) and
> `last-fix-passes-not-independently-reviewed.md`. Not fixed in 0.3.0.

> Update 2026-11-29, second case of the same cause, reported by the
> implementer of the held-back members rule and checked against the code
> (integration branch, 842dbdb): a file the restore holds back, such as
> `history.jsonl`, is listed by `status` as modified until the next save.
> `claude_cfg/pull_manager.py:152-159` (`_record_sync_state`) passes
> `prepared.contents.file_hashes()`, every member of the version, with no
> regard to what the restore wrote. `claude_cfg/sync_status.py:146-150` then
> hashes recorded files "even outside the local tracked list". Auto-save and
> the session notice do not show it: `claude_cfg/autosave_setup.py:42-45`
> says the volatile comparison is "never by `status`, which still lists
> volatile paths". Test gap: `tests/test_restore_held_back_members.py` checks
> only `detect_local_changes` (lines 130 and 139), never `status`. The option
> under Scope to decide covers this case too.

## Symptom

`status` then lists those files as removed, and auto-save makes one extra version.

## Evidence

Reviewer's report, `claude_cfg/pull_manager.py:141-149`: "after a pull the sync state records hashes of every member, including ones that were excluded or left untouched. Status then lists them as removed and auto-save makes one extra version. Read only." Not reproduced. The implementer of the `lastUpdated` rule saw the same family of effect on 2026-11-29: right after a full restore `status` lists `plugins/known_marketplaces.json` as modified, because the state holds the snapshot's hash while the file was left alone.

## Why it matters

One confusing `status` line and one extra automatic version after a restore. Nothing is lost.

## Scope to decide

- Record in the state only what the pull wrote or found matching.

No code change made by this ticket. It is an observation on the record.
