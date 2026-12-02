# On a computer whose tool folder was copied from another computer, `folder scan` marks the other computer's subfolder as `this_computer: true`

Status: CLOSED (2026-11-30), fixed on the integration branch in 8d676c0 (see the note below) · Priority: LOW · Type: cosmetic, wrong label, reasoned from the code · Cost: none

> Closed 2026-11-30: fixed on the integration branch in 8d676c0 (fix: close the
> second-round findings in the folder switch, --from reading and folder scan),
> test `tests/test_history_scan.py:172`
> (`test_on_a_copied_tool_folder_no_history_is_marked_as_this_computers`). Hash
> as of the integration branch, before the merge to `feat/hardening-and-coverage`.
> What the code does at 8d676c0: the first option under Scope to decide was
> taken. `folder scan` builds its manager from `_this_computer_id()`
> (`claude_cfg/cli/folder_commands.py:114-119, 131`), which returns None when
> `build_machine_binding().copied_here()` is true, so `this_computer` is false
> for every entry. Difference from the wording of this ticket: the check is
> `copied_here()` (the kept fingerprint belongs to another machine), not
> `settings_copied(cfg)` that `folder show` uses, so it also applies when the
> config does not name a chosen folder. The second option (the setup skill
> reading `copied_from_another_computer`) was not done. Not run by this
> session: the test was found and read, not executed.

> Noticed on 2026-11-29 during the fixes that followed the independent review of
> the setup feature, reported by an implementer and checked against the code here.
> Reasoned from the code, not reproduced: nothing was run. Not fixed in 0.3.0.
> Lines are as of commit `b58ba24`. The guard that detects a copied tool folder is
> decision row 29 in `docs/DECISIONS.md`; its limits are in
> `the-copied-tool-folder-guard-misses-two-clones-from-before-it-and-machines-that-share-an-id.md`.

## Symptom

After a tool folder is copied from computer A to computer B (Migration Assistant, a backup
restore, a disk clone) and before setup is run again on B, `folder scan` on the shared folder
lists A's subfolder with `this_computer: true`, and the text output prints "this computer"
next to it. It is A's history, not B's. The copied id file still names A's subfolder, and
`folder scan` does not ask whether the tool folder was copied.

## Evidence

Reasoned from the code, not reproduced.

Where `this_computer` is decided, `claude_cfg/history_scan.py:136`:

```
this_computer=computer_id is not None and computer_id == self._this_computer_id,
```

`_this_computer_id` is the id file's content, passed in by the command,
`claude_cfg/cli/folder_commands.py:122`:

```
scanned = HistoryScanManager(ComputerIdStore(computer_id_file()).load()).scan(resolved)
```

Where the copied state is known: `MachineBindingManager.copied_here` and `settings_copied`
(`claude_cfg/machine_binding.py:55-65`). `folder show` asks it
(`claude_cfg/cli/folder_commands.py:106`, `build_machine_binding().settings_copied(cfg)`, and
prints the warning at `claude_cfg/cli/folder_output.py:58-59`). `folder scan` never builds a
binding, and `HistoryScanManager` has no input for it.

The setup skill reads `this_computer` and tells Claude to mark that entry
(`skills/setup/SKILL.md:36`: "Mark this computer's own (`this_computer`)"). Step 1 of the skill
runs `folder show --json`, which carries `copied_from_another_computer`
(`claude_cfg/history_folder_status.py:36`, `:55`), but the skill text at this commit does not
mention that field. The implementer's report said the skill is told not to present the label
that way; the text at `b58ba24` does not show that instruction. The text output prints the
label at `claude_cfg/cli/folder_output.py:65`.

## Why it matters

Cosmetic. Nothing is written or restored on the strength of the label: a save on B is refused
anyway while the tool folder is a copy, and a restore uses the path the user picks. The label can
mislead someone choosing which history to restore from on a new computer, which is exactly the
setup flow a copied tool folder goes through.

## Scope to decide

- Pass the copied state into `HistoryScanManager` and set `this_computer` to false for every entry (or add a `copied_tool_folder` flag to the result) when the tool folder is a copy.
- OR have the setup skill read `copied_from_another_computer` from `folder show --json` and not mark any entry as this computer's in that case.
- OR accept it.

No code change made by this ticket. It is an observation on the record.
