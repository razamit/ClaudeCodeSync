# With auto-save off and no sync state, the session line says no version is saved yet over a history that holds versions

Status: OPEN · Priority: LOW · Type: wrong wording · Cost: none

> Found while fixing decision row 36 point 1, which made auto-save call such a
> save "a full copy of your settings" instead of "the first version". The
> line for auto-save off was left as it is.

## Symptom

`detect_local_changes` (`claude_cfg/autosave_setup.py`) sets
`ChangeReport.first_version` whenever there is no sync state, without
reaching the backend. With auto-save on, the save itself now asks the history
whether it holds versions and labels the save a full copy when it does. With
auto-save off, `unsaved_changes_line` (`claude_cfg/session_hook_lines.py`)
still says "no version of your settings is saved yet. Save one with: ..."
whenever there is no `state.json`, even when the history holds versions.

## Evidence

Read from the code; not reproduced end to end. Reaching it needs auto-save
turned off by hand and `state.json` missing (dropped by a setup from nothing
whose state named a version the new history lacks, or deleted).

2026-12-02, after decision rows 37 and 38 (row 36 is superseded): every setup
from nothing drops `state.json`, and the save at setup writes a new one. The
state is now reached when that save fails, is interrupted or finds no
settings files over versions already in this computer's subfolder of the
chosen folder, and the user then turns auto-save off; or when `state.json`
is deleted by hand.

## Why it matters

The line is untrue in that state, and it is shown at each session start. It
is rare: setup turns auto-save on, so the user must also have turned it off.

## Scope to decide

- Reword the line so it is true in both cases ("no version is saved from this
  computer's current settings yet"), with no backend read.
- OR list the history in the session hook when there is no sync state, at
  the cost of a backend read for a remote backend at session start.
