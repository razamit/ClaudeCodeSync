# The SFTP backend uploads straight to the final name, so an interrupted upload leaves a truncated version

Status: OPEN · Priority: MEDIUM · Type: defect, since 0.2, read only · Cost: none

> Found 2026-11-29 by the independent review of the 0.3.0 fix passes (reviewer:
> Fable 5.2, read-only, scratch folders only). See the progress entry of
> 2026-11-29 (independent review and fix pass) and
> `last-fix-passes-not-independently-reviewed.md`. Not fixed in 0.3.0.

## Symptom

A hook time limit, or a dropped connection, that stops the process in the middle of an upload leaves a partial object under the final name, and it is listed as a version.

## Evidence

Reviewer's report, `claude_cfg/providers/sftp.py:57-62`: "the upload is not written to a temporary name. A hook time limit that kills the process mid-upload leaves a truncated object listed as a version. Read only." Not reproduced; no SFTP server was used (see `remote-backends-and-mcp-cli-exercised-with-mocks-only.md`).

## Why it matters

A truncated snapshot fails when someone tries to restore it, which is the moment it is needed. Only users who chose the SFTP backend are affected; the plugin's local history is not.

## Scope to decide

- Upload to a temporary name and rename on success.
- Check the other remote backends for the same pattern at the same time.

No code change made by this ticket. It is an observation on the record.
