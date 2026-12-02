# `undo` removes a file a restore created outside the tracked folders but leaves the folder it emptied

Status: OPEN · Priority: LOW · Type: cosmetic · Cost: none

> Found 2026-11-29 by the independent review of the 0.3.0 fix passes (reviewer:
> Fable 5.2, read-only, scratch folders only). See the progress entry of
> 2026-11-29 (independent review and fix pass) and
> `last-fix-passes-not-independently-reviewed.md`. Not fixed in 0.3.0.

## Symptom

After a restore that created `hooks/done.sh` (a script captured through a reference from `settings.json`) and an undo of it, the file is gone and an empty `hooks/` folder remains.

## Evidence

Reviewer's report, `claude_cfg/undo_manager.py:220-226`: "undo removes a created file outside the tracked roots but leaves its emptied folder (`hooks/` remained). Reproduced, cosmetic."

## Why it matters

Nothing breaks. The folder is empty and harmless.

## Scope to decide

- Remove a folder that the restore created and the undo emptied.
- OR leave it.

No code change made by this ticket. It is an observation on the record.
