# A literal `${HOME}` inside a saved file is expanded on restore, and the home pattern has no boundary

Status: OPEN · Priority: MEDIUM · Type: defect, since 0.2 · Cost: none

> Found 2026-11-29 by the independent review of the 0.3.0 fix passes (reviewer:
> Fable 5.2, read-only, scratch folders only). See the progress entry of
> 2026-11-29 (independent review and fix pass) and
> `last-fix-passes-not-independently-reviewed.md`. Not fixed in 0.3.0.

## Symptom

Snapshots store this machine's home folder as the token `${HOME}` so a restore elsewhere gets the right path. A file that already contains the literal text `${HOME}` (a shell script, for example) is saved as is, and on restore the token is replaced by the real home path. The restored file differs from the saved one and `status` still reports no change. Separately, the pattern that finds the home path has no boundary, so a home of `/Users/amit` would match inside `/Users/amitraz/...`.

## Evidence

Reviewer's report, `claude_cfg/paths.py:194-196,210-215`: "A script holding `exec \"${HOME}/bin/tool\"` came back as `exec \"/Users/amitraz/bin/tool\"`, and `settings.json` was also reformatted. Status still reports no change. Reproduced." The boundary problem was read, not reproduced.

## Why it matters

A restored script still works on the same machine, so this is not data loss, but the file is silently not what was saved, and a script meant to be portable stops being portable. The boundary problem can corrupt paths for a user whose home folder name is a prefix of another user's.

## Scope to decide

- Escape literal tokens when saving (a format change, so old snapshots need a rule).
- OR apply the token transform only to the file types that need it (JSON config), never to scripts.
- Add a path boundary to the home pattern in either case.

No code change made by this ticket. It is an observation on the record.
