# The README says the restore preview does not ask for approval, but the skill's `allowed-tools` grant may clear after the user's first answer

Status: OPEN · Priority: LOW · Type: unverified claim in the documentation · Cost: none

> Found 2026-11-29 by the independent review of the history folder feature
> (reviewer: Fable 5.2, read-only, scratch folders only). Not fixed in 0.3.0.
> Lines below are as of commit `842dbdb`; fixes for other findings are being
> written now and will move them. Not verified in a live session. Part of the
> wider gap in `plugin-not-tried-in-an-interactive-session.md`, and near
> `command-substitution-under-wildcard-allow-rules-not-tested-live.md`, which is
> about what the same `allowed-tools` patterns match, not about how long they last.

## Symptom

`README.md:86` says: "listing versions, comparing and the restore preview do not
ask, the real restore and the undo always do". The `restore` skill gets that
behaviour from an `allowed-tools` list in its front matter. The reviewer read in the
Claude Code documentation that a skill's `allowed-tools` grant "clears when you send
your next message". The restore skill asks the user questions (which version, which
files, the final yes) and the user answers each one by sending a message. So a
dry-run that happens after one of those answers may ask for approval, which the
README says it does not.

## Evidence

Not verified live. The quoted documentation sentence is the reviewer's reading and
was not re-checked here; the two sides it is set against are in the repository.

The README sentence, `README.md:86` (the same paragraph that explains `setup` and
`history`):

```
`restore`, `undo` and `setup` run only when you type them. ... Nothing that changes
your config runs without a permission prompt: listing versions, comparing and the
restore preview do not ask, the real restore and the undo always do.
```

The grant, `skills/restore/SKILL.md:5-11`:

```
allowed-tools:
  - Bash(config-history history)
  - Bash(config-history history *)
  - Bash(config-history diff)
  - Bash(config-history diff *)
  - Bash(config-history restore --dry-run --point *)
```

Where the skill runs those commands relative to its questions
(`skills/restore/SKILL.md`, steps as numbered there): `history` and `diff` come in
steps 1 and 2, before any question except when the user gave no version. When they
gave none, step 2 asks which version and waits, so the `restore --dry-run --point N`
in step 3 runs after the user's first answer. Step 4 can ask again (all files or
some) and then re-run the dry-run with `--only`, after a second answer.

## Why it matters

Low. This is a prompt, not a safety gap: if the grant has cleared, Claude Code asks
once more before a read-only preview, which is the safe direction. The cost is that
the README makes a promise the skill may not keep, and the skill's own step 5 says the
permission prompt is "a second check, never a replacement" for the confirmation, so
no step depends on the prompt not appearing.

## Scope to decide

- Check it in a live session. The owner is about to do a live restore test, so that
  test is the place to observe it: type `/config-history:restore` with no version,
  answer the "which version" question, and note whether the `restore --dry-run
  --point N` call asks for approval. Then do the same with a version given in the
  command.
- Then correct the README sentence (say the preview normally does not ask, and
  that Claude Code may ask after you answer a question), OR change the skill so the
  preview is the first call after the user's message, OR leave both if the
  live test shows the grant holds.

No code change made by this ticket. It is an observation on the record.
