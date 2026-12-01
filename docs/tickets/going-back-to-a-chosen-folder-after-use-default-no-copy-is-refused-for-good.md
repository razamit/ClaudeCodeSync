# Going back to the same chosen folder after `folder use-default --no-copy` is refused for good, because two different version 2s exist

Status: OPEN · Priority: MEDIUM · Type: missing merge, refusal worded as a dead end · Cost: none

> Update 2026-11-30, the wording part of this ticket is done on the integration
> branch; the merge or renumbering part is not. (1) The refusal now names a way
> out. `claude_cfg/history_copy.py:42-45` (`REUSE_FOLDER_ADVICE`), added in
> `ae0cc60`, is appended to the message at `:121`: "To save to a synced folder
> again, choose a different folder. The versions in this one stay readable with
> --from." Tested at `tests/test_folder_switch_refusals.py:92-111`, which also
> shows that a fresh folder then works. (2) In `c2e53a5` the setup skill
> (`skills/setup/SKILL.md:78`) and the new `HISTORY-FOLDER.md:78` say going back
> without copying is only for a folder that is gone for good, and why. The
> README table row still says "for when the chosen folder is gone"
> (`README.md:298`), without "for good". Hashes as of the integration branch,
> before the merge to `feat/hardening-and-coverage`. Not changed: the two
> version 2s still clash, and no command merges them or keeps the numbering
> apart. The third option under Scope to decide is what the code now does.

> Found 2026-11-29 by the independent review of the history folder feature
> (reviewer: Fable 5.2, read-only, scratch folders only). Not fixed in 0.3.0;
> 0.3.0 changes only the wording of the refusal. Lines below are as of commit
> `842dbdb`; fixes for other findings are being written now and will move them.
> Related by area, but a different case: `folder-use-stops-on-one-damaged-version-with-no-way-to-skip-it.md`
> (a copy that stops on one unreadable version) and
> `undo-after-a-history-folder-switch-says-a-later-push-moved-the-sync-state.md`
> (the state file after `use-default --no-copy`).

## Symptom

A user who switches to a chosen folder, then goes back to the default with
`--no-copy`, can never switch to that same folder again. Both histories have
kept numbering from the same place, so each holds its own version 2 (or 3, and so
on) and the copy refuses to mix them.

## Evidence

Reviewer's run, not re-run here. The sequence, with the output the reviewer saw:

1. The default folder holds version 1.
2. `folder use D` copies it into D.
3. A save makes version 2 in D.
4. `folder use-default --no-copy` switches back without copying; D keeps its version 2.
5. A save makes a different version 2 in the default folder. Auto-save does this
   by itself at the next session start, with no action from the user.
6. `folder use D` now stops:

```
The target already holds a different version 2 ... Nothing was copied and nothing was switched.
```

Exit code 1.

The code that refuses, `claude_cfg/history_copy.py:83-92` (`_refuse_clashes`):

```
taken_ids = {parsed.snapshot_id: name for name, parsed in existing.items()}
for entry in entries:
    name = base_key(entry.key)
    if name not in existing and entry.snapshot_id in taken_ids:
        raise HistoryCopyError(
            f"The target already holds a different version {entry.snapshot_id} "
            f"({taken_ids[entry.snapshot_id]}), so this history cannot continue there. "
            "Nothing was copied and nothing was switched."
        )
```

A version is matched by its object name (`base_key`), so the same number under a
different name counts as a clash. It is called first in `copy_all`
(`claude_cfg/history_copy.py:64-67`), before any file is copied.

Why both sides reach the same number: a save takes the highest id in the history it
writes to, plus one (`claude_cfg/snapshot_store.py:214-216`, `_next_free_id`:
`return max(ids) + 1 if ids else 1`). After `--no-copy` the default folder's history
and D are separate sets, so each continues from its own highest id.

The documents describe `--no-copy` as a way out of a missing folder, not as a way to
leave and come back:

- `README.md:324`: "`--no-copy` switches without copying, for when the chosen folder is gone; the versions stay there"
- `skills/setup/SKILL.md:68` (the missing-folder branch of the "go back" step)
- `claude_cfg/cli/folder_commands.py:40-45` (`--no-copy` help): "such as when the chosen folder is not available"

The command itself also accepts `--no-copy` with the folder present
(`tests/test_folder_unavailable.py:156-162`, `test_no_copy_with_the_folder_present_copies_nothing`),
which is how the sequence above is reachable.

No test covers the refusal: `grep -rn "cannot continue there\|different version\|_refuse_clashes" tests`
finds nothing, and `tests/test_history_copy.py` has no clashing-number case.

## Why it matters

The refusal is correct: mixing two different version 2s would make one of them
unreachable by number. The gap is that no way forward is offered, and the wording
reads as permanent. Nothing is lost: both sets of versions stay on disk, and the
older folder stays readable with `--from` (`claude_cfg/cli/other_history_options.py:10-15`).
A user who really wants one combined history in D has no command for it.

## Scope to decide

0.3.0 changes only the wording: the message will suggest choosing a different
folder. Beyond that:

- Merge on switch: copy the local versions into the folder under new numbers, after
  the folder's highest, and say which old number became which new one.
- OR keep numbering after a switch above the highest number this computer saved in
  the folder it left, so the two sets can never collide.
- OR leave as is, with the wording from 0.3.0 and the README and skill text kept to
  "for a folder that is gone for good".

No code change made by this ticket. It is an observation on the record.
