# The Gist backend reads the response id before checking for an error, and its errors carry the gist id

Status: OPEN · Priority: LOW · Type: defect, read only · Cost: none

> Found 2026-11-29 by the independent review of the 0.3.0 fix passes (reviewer:
> Fable 5.2, read-only, scratch folders only). See the progress entry of
> 2026-11-29 (independent review and fix pass) and
> `last-fix-passes-not-independently-reviewed.md`. Not fixed in 0.3.0.

## Symptom

On a failed first POST the user sees a `KeyError` instead of the HTTP error. Request errors also include the gist id in the URL, and `status` prints that, which inside the plugin puts it in Claude's context.

## Evidence

Reviewer's report, `claude_cfg/providers/gist.py:101-106`: "on a failed first POST, `r.json()[\"id\"]` runs before `raise_for_status()`, so the user sees a `KeyError`. Read only. Request errors also carry the gist id in the URL, and `status` prints that into Claude's context."

## Why it matters

A confusing error for a user setting up the Gist backend. A secret gist's id is what protects it, so it should not be printed where it is not needed.

## Scope to decide

- Call `raise_for_status()` first.
- Strip or shorten the URL in errors shown to the user.

No code change made by this ticket. It is an observation on the record.
