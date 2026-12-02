# `undo` reports a conflict when a restore really changed `known_marketplaces.json` and Claude Code then refreshed its timestamp

Status: CLOSED (2026-11-30), fixed on the integration branch in 8a60a38 (see the note below) · Priority: LOW · Type: defect, narrow case · Cost: none

> Closed 2026-11-30: fixed on the integration branch in 8a60a38 (fix: close the
> verification findings in save and restore names, references, undo and the plugin
> installer), test `tests/test_undo_after_refresh.py:66`
> (`test_refreshed_timestamp_alone_does_not_block_undo`). Hash as of the
> integration branch, before the merge to `feat/hardening-and-coverage`.
> What the code does at 8d676c0: the first option under Scope to decide was
> taken. A restore records, for each file it writes that has a volatile-values
> rule, a hash of the content without `lastUpdated`
> (`claude_cfg/backup_manager.py:64` `written_stable_hashes`, `:140-197`
> `_stable_hashes_of`; the rule is `claude_cfg/volatile_values.py`,
> `marketplaces_without_timestamps` and `stable_values_hash`).
> `UndoManager.changed_since_pull` (`claude_cfg/undo_manager.py:223-247`) skips a
> file whose current bytes differ from the written hash but whose stable hash
> matches the recorded one (`_only_volatile_values_changed`, `:249-258`).
> Still true by design: a real edit is still a conflict
> (`tests/test_undo_after_refresh.py:73`), and a backup made before 8a60a38 has
> no stable hash, so undo decides by the bytes there
> (`tests/test_undo_after_refresh.py:81`). Not run by this session: the test
> was found and read, not executed.

> Found 2026-11-29 while fixing the restore preview. See the progress entry of
> 2026-11-29 (independent review and fix pass). Related:
> `pull-records-hashes-of-files-it-did-not-write.md`.

## Symptom

A restore that overwrites `plugins/known_marketplaces.json` because of a real difference (a marketplace added or removed) records the hash of what it wrote. On the restart the skill asks for, Claude Code rewrites `lastUpdated` in that file. `undo` then stops and lists the file as edited after the restore.

## Evidence

Implementer's report of 2026-11-29 (Opus 5.5, `lastUpdated` rule): "`UndoManager.changed_since_pull` compares the raw hash with `written_hashes`." A test run with the new rule disabled reproduced the conflict. Before the rule this happened after every restore followed by a refresh; with the rule it happens only when the file really differed.

## Why it matters

The user has to resolve a conflict about a file they did not edit. It is rare: the marketplace list must have changed between the two versions.

## Scope to decide

- Record in the backup a hash of the content without `lastUpdated` (a manifest format choice).
- OR have undo apply the same rule when it checks this file.

No code change made by this ticket. It is an observation on the record.
