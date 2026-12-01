# A tracked root that is a symlink to another place inside the Claude folder lets `restore --exact` delete files the version has, under the alias name

Status: OPEN · Priority: LOW · Type: defect, reproduced, contrived layout · Cost: none

> Found by the independent check (Fable 5.2, read-only, scratch copy) of commit
> `1ffcba0` on 2026-12-01 and not fixed in 0.3.0, by the rule that medium or
> higher is fixed and low gets a ticket. It is older gate behaviour, not introduced
> by `1ffcba0`. Lines are as of `1ffcba0`. Related by area: the restore-side symlink
> reports closed by `1ffcba0` (`debug/latest`) and
> `undo-can-write-through-a-symlink-that-now-sits-at-a-path-the-restore-deleted-onto-another-file-in-the-claude-folder.md`
> (the undo side).

## Symptom

If a tracked root such as `notes` is a symlink to another place inside the Claude
folder, `restore --exact` plans to delete the files under that place through the
alias name, even when the version holds the same files under their real name. The
files are really deleted. The preview does list them, under the alias name, and
undo puts them back correctly.

## Evidence

Reproduced by the independent check of 2026-12-01. Nothing was run on Windows. Scratch
test (may be cleared by a reboot, so the steps and output are written out here):
`/private/tmp/claude-501/-Users-amitraz-Projects-Utilities-claude-cfg/6391ecb7-e87f-4b8f-8a4d-2bcd22394cc6/scratchpad/check-u1u2/tree/tests/test_check_q4.py`.

Case 1: `notes -> commands`. The version and the disk both have `commands/x.md`.
Plan: `to_delete ['notes/x.md']`, `unchanged ['commands/x.md']`. After apply,
`commands/` holds only `n.md`; `x.md` is gone although the version has it.

Case 2: `notes -> <the Claude folder itself>`. Plan:
`to_delete ['notes/CLAUDE.md', 'notes/commands/x.md', 'notes/settings.json']`, all
really deleted. `history.jsonl` and `projects/` were refused, and
`.credentials.json` was kept.

Code: `claude_cfg/delete_gate.py:71-89` (`landing_refusal`). The landing is the
resolved parent plus the file's own name. It returns None at line 86 when the landing
has the same identity as the file's own path, and at line 89 for every other landing
that is inside the folder and is neither excluded (checked just before) nor in the
denied-for-reference list. So any landing inside that is not excluded or denied is
allowed, whether or not the version holds that path.

## Why it matters

Low. The layout is contrived: a tracked root that is a symlink into the same Claude
folder. The user sees the paths in the preview, and undo restores the files. The
cost is that `--exact` can remove files that the version itself contains, in a
second place, and reaches files the user did not expect (`settings.json`,
`CLAUDE.md`) in case 2.

## Scope to decide

The reviewer's possible fix, as an option:

- Refuse a delete whose landing differs from its own name when the landing is a path the version holds, or is outside the tracked roots.
- OR leave as is, since the preview shows the alias paths and undo restores them.

No code change made by this ticket. It is an observation on the record.
