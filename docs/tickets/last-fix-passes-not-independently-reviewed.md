# The last fix pass on the tool and the fix pass on the plugin were not independently reviewed

Status: CLOSED (2026-12-01), scope covered by independent reviews and fix rounds, last commits `6489c51` and `1ffcba0` on `worktree-agent-a811d4513149bf0be` · Priority: MEDIUM · Type: review gap · Cost: none

> Closed 2026-12-01 by the session that filed the last batch of tickets, on the
> planner's instruction. This ticket's scope was one independent review limited to
> the diff of the passes that had none. That is covered: the three passes it names
> were read by an independent reviewer (Fable 5.2, read-only) on 2026-11-29, and
> three independent reviews by Fable 5.2 on 2026-11-29 and 2026-11-30 followed,
> answered by three fix rounds: the first (`c9eb5a3`, `ae0cc60`, `c2e53a5`), the
> second (`7136981`, `8d676c0`) and the third and final one (`6489c51`, then
> `1ffcba0`, which answers the final check of the restore fixes). The two last
> commits are on the integration branch `worktree-agent-a811d4513149bf0be`; hashes are
> as of that branch, before the merge to `feat/hardening-and-coverage`. The note of
> 2026-11-30 below said that closing was the owner's call after the final check had
> reported. What the later review passes left open is filed as tickets of their own on
> 2026-12-01 (for example `a-restore-that-cannot-write-one-file-stops-half-way-and-the-backup-still-lists-the-files-it-never-wrote.md`).
> Not claimed by this closing: a separate independent read of `6489c51` and `1ffcba0`
> on their own. The progress entry of 2026-11-30 in `docs/PROGRESS.md` is the place
> that should name this ticket as closed; this pass did not write it. The text below is
> kept as it was, including the additions that were still uncommitted.

> Update 2026-11-30, what has been independently reviewed since: all three
> passes named in this ticket and its update of 2026-11-25 (the second fix pass,
> the plugin fix pass and the easy-flow fix pass) were read by an independent
> reviewer (Fable 5.2, read-only, scratch folders) on 2026-11-29, together with
> commit `2309a20`: eight findings, fixed on the integration branch in
> `a51bb83`, `964ec5d` and `901e74f`; the reviewer then verified that combined
> fix pass, and its findings were fixed in `8a60a38`. On 2026-11-29 and
> 2026-11-30 three further independent reviews (reviewers on Fable 5.2,
> read-only) read `8a60a38`, the history folder code, and the setup skill and
> its docs. They were answered by a first fix round (by their subjects
> `c9eb5a3`, `ae0cc60` and `c2e53a5`), a fix check, and a second fix round
> (`7136981` and `8d676c0`). A final check of the second round was still
> running when this note was written; its result is recorded in the progress
> entry of 2026-11-30 in `docs/PROGRESS.md`. Hashes as of the integration
> branch, before the merge to `feat/hardening-and-coverage`.
> Where that leaves this ticket: its own scope (one independent review limited
> to the diff of the unreviewed passes, before publishing) looks fully covered
> by the review of 2026-11-29 and the reviews that followed. Whether to close
> it is the owner's call, after the final check of the second round has
> reported; this note does not close it.

> Update 2026-11-25, easy-flow work: a third pass joins the two below. The
> easy-flow build was independently reviewed (9 findings), and the fix pass
> that answered them (`590 passed` to `624 passed`, 23 files) was checked by
> both suites, a throwaway-home run and the planner reading the skills and
> `restore_selection.py`, `time_display.py`, `cli/output.py` and
> `program_name.py`, but not by an independent reviewer. Its widest part is the
> reworded hints across 13 code files (decision row 17).

## Symptom

Two rounds of fixes were checked by the test suite and by end-to-end runs, but
not by a reviewer reading the code with fresh eyes. Both earlier reviews found
problems that the tests of the time did not, including problems introduced by
fixes.

## Evidence

Sequence on 2026-11-25:

1. First build of the tool: independent review found 8 significant problems.
2. First fix pass (21 items): the same reviewer verified it and found 2 new
   problems the fixes introduced (case folding applied on every filesystem;
   `undo` stranding MCP servers), plus 7 smaller ones.
3. Second fix pass (items A to I, `301 passed` to `353 passed`): **no review**.
   It changed path matching, the encryption envelope and its bounds, the
   passphrase check against the backend, the Gist limits and display text
   cleaning.
4. Plugin and auto-save build: independent review found 5 significant problems.
5. Plugin fix pass (12 items, `470 passed` to `523 passed`): **no review**. It
   changed the `plugins/` allowlist and volatile paths, the installer (build
   beside and swap, back-off), skill permissions, time budgets and the local
   wording.

Both unreviewed passes were followed by a full suite run on Python 3.12 and
3.9.6 and by an end-to-end run in a throwaway home; the plugin pass also by
three headless real sessions.

## Why it matters

Step 2 is direct evidence that a fix pass on this code can add defects that its
own tests pass. The areas touched in steps 3 and 5 include deletion rules,
encryption parameters and an installer that removes old environments.

## Scope to decide

- Run one more independent review limited to the diff of those two passes
  before publishing.
- OR publish from the own marketplace first and review before any directory
  submission.

No code change made by this ticket. It is an observation on the record.
