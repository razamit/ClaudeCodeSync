# A snapshot member spelled with a Windows 8.3 short name may get past the exclusion filter

Status: OPEN · Priority: LOW · Type: unverified, Windows only · Cost: none

> Found 2026-11-29 by the independent review of the 0.3.0 fix passes (reviewer:
> Fable 5.2, read-only, scratch folders only). See the progress entry of
> 2026-11-29 (independent review and fix pass) and
> `last-fix-passes-not-independently-reviewed.md`. Not fixed in 0.3.0.

## Symptom

The filter that keeps a restore out of `projects/`, the plugin data folder and similar places compares names. On Windows a folder can also be reached through its short name, such as `PROJEC~1/x`.

## Evidence

Reviewer's report, finding 1: "Not tested: on Windows an 8.3 short name such as `PROJEC~1/x` may get through the same way." The `./` and `//` spellings from the same finding were fixed in the 2026-11-29 fix pass; this spelling was left out of it on purpose.

## Why it matters

It needs someone who can write to the user's history folder or backend, and such a person can already plant hooks in `settings.json`, so the added power is small. The plugin is not yet run on Windows at all (`plugin-launcher-untested-on-windows-and-linux.md`).

## Scope to decide

- Resolve the destination on disk and check the resolved relative path against the filter, on Windows.
- OR refuse member names that contain `~` followed by a digit in a component.

No code change made by this ticket. It is an observation on the record.
