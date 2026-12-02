# Implementation Progress

Newest entry first. One entry per completed unit of work: dated headline,
scope note, status marker (✅ DONE / 🟡 PARTIAL / ⛔ NOT STARTED), proof,
files touched, cross-refs to decisions and tickets. Never rewrite old entries.

---

**2026-12-02: Release 0.3.0: the `config-history` Claude Code plugin, where setup comes first, with encryption, a chosen history folder, safe restore and undo (release, changelog + release record; carriers unchanged). ✅ DONE**
The owner tested the plugin live and asked to commit, push, merge and publish. Carriers before and after: `pyproject.toml` `version = "0.3.0"`, `claude_cfg/__init__.py` `__version__ = "0.3.0"`, `.claude-plugin/plugin.json` `"version": "0.3.0"`; they have read 0.3.0 since the work began, so the cut edits none of them, and `tests/test_plugin_manifest.py` (39 passed) holds them equal. Bump: minor, pre-1.0 with things Added, per decision row 2. Section `## [0.3.0] - 2026-12-02` is the former `## [Unreleased]`: 91 bullets (Added 38, Changed 24, Fixed 17, Security 12) from nine stamped entries (2026-11-25 four, 2026-11-29 two, 2026-11-30, 2026-12-01, 2026-12-02), all nine flipped from `[unreleased]` to `[0.3.0]`; backfilled stamps: 0. The reconciliation is by entry, not bullet by bullet: every entry has bullets in the section, but only 22 bullets carry a date, since the dating rule arrived on 2026-11-30, so a bullet with no entry behind it would not show. Pinned versions in `scripts/plugin-constraints.txt` reviewed as `docs/RELEASES.md` asks and kept: installed fresh with the pins on Python 3.9.6 and 3.12.10, `claude-cfg 0.3.0` runs on both; cryptography 51.0.0 exists and was not adopted at the cut. Proof of the code is in the entries above: `1652 passed` locally on 3.12 and 3.9.6, CI green on all 15 jobs. Tag: pending at this commit; the owner asked for the publish, so the tag is made and pushed after PR 8 is merged, and the result is recorded in `docs/RELEASES.md`. Files: CHANGELOG.md, docs/PROGRESS.md, docs/RELEASES.md, the new ticket, and the post draft in `docs/posts/` (its text now says to start a new session before setup). [Update, 2026-12-02: published. PR 8 merged into main as `012a862`. Before tagging I checked that `12bd81d` is on origin/main, that no `v0.3.0` tag existed locally or on origin, and that the three carriers and `## [0.3.0] - 2026-12-02` are in `12bd81d`. Annotated tag `v0.3.0` on `12bd81d`, pushed. Release run 46898927741, attempt 1: build green, "Publish to PyPI" refused with `invalid-publisher`, GitHub release skipped. Cause: PyPI's only trusted publisher for `claude-cfg` was `razamit/claude-cfg` (any environment), and the repository has been `razamit/config-history` since row 16, so GitHub's token named a repository PyPI did not know. Nothing reached PyPI. The owner logged in to PyPI in his Chrome; with his yes I added a GitHub publisher `razamit/config-history`, `release.yml`, environment `pypi`, and PyPI listed it. Attempt 2 (failed jobs only): all three jobs green. Verified from outside: `pip index versions claude-cfg` lists 0.3.0, 0.2.0, 0.1.0; `pip download claude-cfg==0.3.0 --no-deps` fetched `claude_cfg-0.3.0-py3-none-any.whl`; the PyPI JSON shows the wheel and sdist uploaded at 14:13 UTC; `gh release view v0.3.0` shows a release that is neither a draft nor a prerelease, with both files. In an empty scratch config folder, `claude plugin marketplace add razamit/config-history` and `claude plugin install config-history@config-history` cloned main and installed plugin version 0.3.0. The old `razamit/claude-cfg` publisher is still on PyPI and matches nothing; `docs/RELEASES.md` records the new one. The post draft's privacy gate now passes.]

**2026-12-02: Nothing is saved until the tool is set up: `/config-history:setup` comes first and asks where to save, and a setup on a computer that had one before is a fresh start (code + tests + docs + skills, offline, not committed, no spend beyond tokens). 🟡 PARTIAL [0.3.0]**
Trigger: the owner read the draft X post's line "there is no setup step" and said the plugin must not work until the user has typed the setup command and chosen where to save: its own folder or another one. Four routes were laid out; he chose the plain gate, inside 0.3.0 before PR 8 is merged (row 34). What changed. (1) "Set up" means a config file exists, and nothing writes one by itself any more: `load_or_create_config` is gone, `claude_cfg/setup_gate.py` holds the rule and the messages. With no config the session hooks save and prune nothing, and session start shows one line at most once a day: "config-history is installed but not set up, so nothing is saved. Type /config-history:setup to choose where to save your history." Every command that needs a history refuses with exit 1 and writes nothing, under both command names (row 17's wording tiers); `folder show`, `folder scan`, `folder use`, `folder use-default`, `init`, every `--from` read and `undo` still work and leave no config behind. `folder show --json` has a new `setup` value, "none". (2) `/config-history:setup` offers the plugin's own folder first (step 10: summary, "Set this up now?", a clear yes, then `folder use-default`), then a chosen folder, then restore; the other three skills say it is not set up and point there. (3) Setup saves a version at once and prints its report before that save, so an interrupt cannot hide where a new key file is (rows 35 and 38). (4) The first-use build of the Python environment is called installing; "set up" means only choosing where to save. (5) `~/.claude-cfg` is owner-only also when a terminal `restore --from` is the first command. (6) A setup from nothing never reads what an earlier setup left: the tool's own history folder is renamed beside itself to `history-earlier-<date>-<time>` on both routes, an unreadable one included, put back if the setup fails before the config is written, and leftover sync state is dropped (rows 37 and 38). (7) A save with no record of the last one, into a history that already holds versions, is labelled "a full copy of your settings". How it got there, honestly: an implementer (Opus 5.5) built row 34, and five independent checks (Fable 5.2, the last at medium effort) each followed a round. The gate held from the first check on. Every later finding was in one rare state, a computer that was set up before and lost its `config.json`. I first chose to adopt the earlier versions into the new history (row 35 point 2, refined by row 36); the second and third checks reproduced old data blocking setup in new ways each time (a key file copy refused, stale or lost sync state, passphrase-encrypted leftovers that could not be set up at all, a lost key or one damaged file refusing every route), so row 37 reversed that choice to a rename that opens no file, and row 38 closed what the fourth check found in it (no way back to the plugin's own folder, a silent Ctrl+C, an unreadable folder stopping setup). The fifth check found no blocker and three low points: one fixed (skill step 4 now offers a restore when `setup` is "none"), two filed. Proof: `1646 passed in 129.88s` on `.venv` (Python 3.12) and `1646 passed in 55.59s` on Python 3.9.6, both my own runs after the last edit; `1462 passed` before this work. The reviewers ran the tool by hand in temporary home folders: every command under both names before setup (no config, no history folder, no save), the real hook script, renames over plain, encrypted, passphrase, damaged, unreadable and symlinked leftovers with no version lost in any, two setups at once, and a 20-command sequence on a set-up computer against a `git archive HEAD` copy, where the only differences are the announced ones (the "Kept the N version(s) already saved in this folder." line with a true count, the full-copy label, the save at setup). Mutations of the new code (put-back check removed, save swallowing interrupts, move removed, report after the save, label fallback) each fail at least one test. Not verified, which is why this is PARTIAL: Windows (new tests carry skips with reasons; only CI can run it, and nothing is pushed); a live plugin session inside Claude Code, skills included (they were walked as text against real command output); a history folder owned by root; a real disk-full or Ctrl+C signal (both injected). Nothing is committed, so CI has not run on any of it and PR 8 needs a new green run. Files: `git diff --stat` says 78 tracked files, 1189 insertions, 348 deletions; new are `claude_cfg/setup_gate.py`, `earlier_history.py`, `earlier_history_move.py`, `save_at_setup.py`, `folder_switch_commit.py`, `folder_switch_result.py`, and the tests `setup_helpers.py`, `earlier_versions_helpers.py`, `test_not_set_up.py`, `test_not_set_up_hooks.py`, `test_setup_from_nothing.py`, `test_setup_in_a_folder_from_nothing.py`, `test_setup_over_earlier_versions.py`, `test_setup_report_and_save.py`, `test_unreadable_earlier_history.py`; changed are the hook and wrapper (`scripts/config_history_hook.py`, `config_history_state.py`, `bin/config-history`, `hooks/hooks.json`), the folder switch and auto-save modules, the four `skills/*/SKILL.md`, README.md, HISTORY-FOLDER.md, SECURITY.md and the `[Unreleased]` section of CHANGELOG.md, rewritten in place. [Update, 2026-12-02, after the push: committed as `781856a` (the change and its logs) and `d8ed0a4` (the post files) and pushed. CI run 46873858023 on `d8ed0a4`: 13 of 15 jobs green, all five Windows jobs and Python 3.9 on Linux among them, which is the first time this change ran on Windows. `macos-latest` 3.10 was cancelled by GitHub for lack of a runner and ran nothing. `macos-15-intel` 3.9 failed 2 of 1646: `test_setup_moves_an_unreadable_history_aside` for a history folder at mode 000, with "could not be moved aside ... (Permission denied). Nothing was changed." That runner refuses to rename a folder its owner may not write to; Linux and the arm64 Macs allow it. So row 38 point 2 did not hold on such a system, a product gap and not only a test problem. Fix by an implementer (Opus 5.5, medium), read by me: on a refused rename of a real folder with no owner write bit, `claude_cfg/earlier_history_move.py` gives the owner access to that folder alone, renames it once more and puts the original mode back, for the move and for the put-back; a symlink is never touched, and a refused chmod or a second refusal gives the same refusal with the mode unchanged. Six new test cases in `tests/test_unreadable_earlier_history.py` simulate the refusal, since it cannot be produced on this machine; three of them fail without the fix. `1652 passed` on Python 3.12 (implementer's run) and on 3.9.6 (mine). The real check is the next CI run on the Intel runner. Second update, same day: run 46877705698 on `014e6c8`: 14 of 15 green, `macos-latest` 3.10 included this time. On `macos-15-intel` 3.9 the two tests that failed now pass, so the fix works on the system it was written for (`1 failed, 1651 passed`). The one failure was a new test, `test_a_rename_the_system_allows_changes_no_mode`, which used the real rename and so assumed the very thing that runner refuses. Test only: it now injects a rename that allows it on any platform. `1652 passed` on Python 3.9.6 after that edit. Third update, same day: the test fix is `3d58983`. Run 46879271536 on it: 14 of 15 green, `macos-15-intel` 3.9 and all five Windows jobs among them, and no test failed in any job. `macos-latest` 3.10 was cancelled in the run and in one rerun, both times with "The job was not acquired by Runner of type hosted even after multiple attempts"; it passed on `014e6c8`, which differs from `3d58983` in one test file and this entry. So no single run is green on all 15 yet, and PR 8 still shows as unstable for that reason only. Fourth update, same day: run 46884609674 on `1c03a42` (the third update above, docs only on top of `3d58983`) is green on all 15 jobs, `macos-latest` 3.10 included. That is the full green run PR 8 needed for this change. Fifth update, same day: the live test. Preparing it showed that the plugin on the owner's computer, installed from the repository folder, was still running the code from before this change: its private environment holds a copy that is rebuilt only when the version or the folder changes (ticket `a-plugin-installed-from-a-folder-keeps-running-old-code-until-its-version-changes.md`). I then ran the real hook script and wrapper end to end in scratch folders, with a real install from PyPI into an empty data folder (10 seconds): the first-session line, the wrapper's "has not finished installing", no config after start and end hooks, both refusals, `folder use-default` with "Saved version 1", a deleted config, `folder use <folder> --encrypt` with the "Moved the 1 earlier version(s)" line, and the way back with "Copied 1 version(s)". The owner refreshed his plugin's environment, ran the test steps in a live Claude Code session with the tool folder pointed at a test folder, and reported "looks good". With Windows green in CI and this, the two open points of this entry are closed; a root-owned history folder and a real disk-full remain unverified.] Decisions: rows 34 (the owner's), 35, 36 (superseded), 37 and 38. Tickets: closed `history-from-writes-a-default-config-on-a-new-computer-though-it-only-reads.md`; opened `an-empty-or-non-object-config-file-makes-folder-show-and-setup-die-with-a-bare-python-error.md`, `config-set-tracked-stores-a-json-list-as-a-string-and-the-next-save-dies-with-a-typeerror.md`, `with-auto-save-off-and-no-sync-state-the-session-line-says-no-version-is-saved-yet-over-a-history-that-holds-versions.md`, `restoring-from-the-tool-folder-through-the-setup-skill-trips-on-root-histories-and-the-skipped-folder-line.md`, `a-hard-kill-between-moving-the-earlier-history-aside-and-the-config-write-leaves-it-in-a-folder-folder-show-does-not-mention.md` and `a-failure-right-after-the-config-write-of-a-setup-prints-only-a-bare-error-although-the-setup-went-through.md`. Also in the working tree, docs only: the first post files in `docs/posts/` (a Hebrew X draft with its `.txt` copy, `IDEAS.md`, a provisional `VOICE.md`); the draft's privacy gate is failed until this is committed, PR 8 is merged and 0.3.0 is tagged.

**2026-12-01: First CI run of the setup feature: eight tests failed on Windows, all eight were tests that did not hold there, fixed with no product change; 13 of 15 jobs green, two macOS jobs never got a runner (tests only + one ticket, no spend beyond tokens). 🟡 PARTIAL**
Follows the entry below. The owner asked for the logs to be committed and the
branch pushed (`89d86f3`). CI run 46664079697 on it: Linux and macOS green
on every Python version that ran, Python 3.9 included; all five Windows jobs
red with the same eight tests (`8 failed, 1317 passed, 115 skipped in
78.81s` on 3.12). An implementer (Opus 5.5) read the log and the code and
found no product defect in any of them. (1) Six tests in
`tests/test_installer_back_off.py` fed the POSIX exit codes `-9`, `-15`,
`-1`, `-2`; on Windows `was_interrupted` in
`scripts/config_history_process.py` counts only the Ctrl+C code
`0xC000013A` as interrupted, by design since `c9eb5a3`, so Windows rightly
treated them as ordinary failures. The tests now pin the rules they mean
through two fixtures (`posix_exit_codes`, `windows_exit_codes`), three are
run under both, and two new ones cover Ctrl+C on Windows and a negative code
under the Windows rules. Checked by making the product default to Windows
for one run: the old tests failed with exactly the CI set, the new file
passed 31 of 31; the product file was put back unchanged. (2)
`tests/test_history_scan.py` made a folder with ESC and a newline in its
name, which Windows cannot hold (`WinError 123`); that case is skipped on
Windows with a reason and a second name Windows can hold (U+009B, U+2028,
U+202E) runs everywhere. (3) `tests/test_snapshot_text_cleaning.py` built a
version with a control character in a member name, which Windows now refuses
on opening (`7136981`, `1ffcba0`), so the test never reached the printing
code. The refusal message was read and is already clean (`repr` of the name,
then `print_error`), and the CI log showed it on one line. That case is
skipped on Windows; a name Windows can hold runs everywhere; a new test
fakes the Windows rules and checks the refusal is one clean line; U+2028 and
U+009B joined the hidden set the cleaning tests check, and switching off the
line-separator rule made the new variant fail as it should. Commit `a0e6da5`,
three test files, 148 insertions, 32 deletions. Proof: locally `1462 passed
in 117.42s` (planner's run; `1452` before). CI run 46668889176 on `a0e6da5`:
windows-latest 3.9 to 3.13 all green (`1333 passed, 117 skipped in 113.27s`
on 3.9), ubuntu 3.9 to 3.13 all green (`1459 passed, 3 skipped in 91.92s` on
3.9), macos-15-intel 3.9 `1462 passed in 122.48s`, macos-latest 3.12 and
3.13 green. This is the first time the setup feature's code and tests ran on
Windows and on Python 3.9.
Honest limits. The run is marked failed: macos-latest 3.10 and 3.11 were
cancelled by GitHub twice (first run and a rerun of only those two) with
"The job was not acquired by Runner of type hosted even after multiple
attempts", so those two have not run on `a0e6da5`. Both passed on `89d86f3`,
which differs only in the three test files. [Update, 2026-12-01, later the
same day: run 46675822795 on `97e799c`, the commit of this entry, docs only
on top of `a0e6da5`: 13 of 15 green, macos-latest 3.10 and 3.12 among them.
macos-latest 3.11 and 3.13 were cancelled for lack of a runner in the run
and in two reruns of those jobs. So 3.13 last passed on `a0e6da5`, and 3.11
has not run since `89d86f3`. No job has failed a test since `a0e6da5`. PR 8
still needs one run that is green on all 15 before the merge.] [Update,
2026-12-01, last: run 46682052064 on `c8111a3` (the note above, docs only
on top of `a0e6da5`) is green on all 15 jobs, macos-latest 3.11 and 3.13
included. That is the full green run PR 8 needed.] Green on
Windows means the tests
pass there, most of them against faked rules; 117 tests are skipped on
Windows, and nobody has used the tool or the plugin on a Windows machine.
Two of the new test names are only reasoned to be holdable on Windows; CI
passing there is the evidence. Opened:
`on-windows-a-start-hook-ended-by-task-manager-counts-as-a-broken-environment-because-only-ctrl-c-counts-as-interrupted.md`
(72 files in `docs/tickets/`). Still to do, unchanged from the entry below:
the owner's live run of `/config-history:setup` and the restore test, then
the 0.3.0 cut, PR 8, the tag. No changelog bullet: nothing a user sees
changed. Files: `tests/test_installer_back_off.py`,
`tests/test_history_scan.py`, `tests/test_snapshot_text_cleaning.py`, this
file and the ticket.

**2026-12-01: Last fix round landed, its check done and one more fix made, the setup feature fast-forwarded onto `feat/hardening-and-coverage`, logs brought up to date (code + tests + docs, no spend beyond tokens). 🟡 PARTIAL [0.3.0]**
Follows the entry below, from its handoff. Round 3 restore side (`ee37323`)
was cherry-picked onto the integration branch as `1ffcba0` with no conflict
(README merged by itself and stayed at 554 lines): `1447 passed in 111.23s`.
One focused check of that commit by a reviewer (Fable 5.2, read-only, a
scratch export, macOS, Python 3.12.10), limited to the HIGH finding it
answers (U1) and to U2. What it verified, by tests it wrote through the fake
home: after a restore that finishes with refused and failed deletes mixed in
(two gate refusals, one delete failing in a read-only folder, three real
deletes, one overwrite, one create) the backup's deleted list equalled the
files really gone, and plain `undo` gave back a byte-identical folder with no
`--force`; planner, writer and undo use the one gate in
`claude_cfg/delete_gate.py`; no write or delete landed outside the Claude
folder in any variant (`..` forms, absolute paths, symlinked roots and
parents, other-case spellings on a case-insensitive disk, `~/.claude` itself
a symlink, a symlink made between the plan and the apply). What it found:
one MEDIUM, reproduced: a restore that stops part way (a write that fails,
or Ctrl-C between two deletes) leaves a backup listing everything planned as
done, so plain `undo` named four untouched files as changed and refused, and
`undo --force` overwrote a real edit made after the stop. By the stopping
rule it was fixed: an implementer (Opus 5.5) wrote five tests that failed
(`5 failed in 0.08s`: `UndoConflictError` twice, wrong conflict lists three
times), then made a file that is already as it was before the restore never
a conflict and never rewritten, on a first undo as well as a retry (two
conditions, `claude_cfg/undo_manager.py` and `claude_cfg/undo_files.py`), and
made SECURITY.md and README.md say so and state the one case where undo
still stops (decision row 33). The planner read the diff and reran the
suite: `1452 passed in 112.39s`, README 554 lines. Four LOW findings, all
reproduced, went to tickets, not fixes:
`undo-can-write-through-a-symlink-that-now-sits-at-a-path-the-restore-deleted-onto-another-file-in-the-claude-folder.md`,
`a-failed-backup-copy-leaves-a-folder-without-a-manifest-that-is-read-as-an-old-version-backup-and-blocks-undo.md`,
`a-tracked-root-that-is-a-symlink-inside-the-claude-folder-lets-exact-restore-delete-files-under-the-alias-name.md`
(new), and an update with five reproduced variants to
`undo-still-stops-half-way-when-putting-a-saved-file-back-is-refused-as-unsafe.md`.
The owner answered three questions: fast-forward and rebuild the plugin
environment, yes; a folder switch keeps the automatic saving setting (row
31, refines row 23); row 29 confirmed as written (row 32). Then
`git merge --ff-only worktree-agent-a811d4513149bf0be` on
`feat/hardening-and-coverage`: HEAD `176cc75`, 17 commits ahead of the pushed
`71755b6`, and
`~/.claude/plugins/data/config-history-config-history/install-marker.json`
removed so the plugin environment is rebuilt at the next session start.
Logs: a last ticket batch (Sonnet 5.5): seven new tickets, further redirect
forms added to
`a-path-inside-an-echoed-string-in-a-settings-file-is-read-as-an-output-target-and-not-followed.md`,
and `last-fix-passes-not-independently-reviewed.md` closed; 71 files in
`docs/tickets/`. The changelog draft applied to `## [Unreleased]` (Sonnet
5.5, medium): 11 Added, 4 Changed, 3 Fixed, 2 Security, 12 existing bullets
corrected, plus one Fixed bullet for `176cc75`. The entry below written
(Sonnet 5.5) and read by the planner.
`a-restore-that-cannot-write-one-file-stops-half-way-and-the-backup-still-lists-the-files-it-never-wrote.md`
goes from MEDIUM to LOW: its main symptom is what `176cc75` fixes, and the
manifest and MCP record of a stopped restore stay open there.
Honest limits, which is why this is partial. `176cc75` itself had no
independent review: the reviewer tried the same two-line change in a scratch
copy (`1447 passed, 1 skipped` there) and the planner read the diff, nothing
more. Nothing was run on Windows; the reviewer read the Windows parts of
`1ffcba0` and could not confirm real Windows behaviour. The branch is not
pushed, so CI has not run on any of the 17 commits and Python 3.9 has not
run on them. The rebuilt plugin environment has not been seen to start. The
owner has not yet run `/config-history:setup` live, and the interactive
restore test from 2026-11-29 is unfinished (its test line is still at the
end of `~/.claude/CLAUDE.md`). The docs below are not committed. Not
started: the 0.3.0 cut, the merge of PR 8, the tag, the switch of the
owner's install to GitHub, Dependabot PRs 6 and 7. Finished agent worktrees
under `.claude/worktrees/` are still there.
Files: on the branch since `1ffcba0`, `claude_cfg/undo_files.py`,
`claude_cfg/undo_manager.py`, `tests/test_undo_after_stopped_restore.py`
(new), README.md, SECURITY.md (5 files, 153 insertions, 13 deletions).
Uncommitted in the main checkout: `CHANGELOG.md`, `docs/DECISIONS.md` (rows
22 to 33), `docs/PROGRESS.md` (this entry and the two below),
`docs/tickets/last-fix-passes-not-independently-reviewed.md`, and 55 new
files in `docs/tickets/`. Decision rows 31 to 33. Release line unchanged:
carriers at 0.3.0, latest tag `v0.2.0`.

**2026-11-30: The `/config-history:setup` feature (choose the history folder, set up a new computer from one), the independent review of the setup feature and its fixes (three reviews), three fix rounds and the checks between them (code + skill + docs + tests, no spend beyond tokens). 🟡 PARTIAL [0.3.0]**
Follows the entry below. Decision rows 23 and 24 asked for a guided setup:
each computer saves its own history in `<folder>/<computer id>/` of a folder
the owner picks (a Google Drive folder, for backup), and a new computer
restores from another one's history there. Built in order: the command line
core (`b0da3d4`, `26f6242`: `folder show`, `folder scan`, `folder use`,
`folder use-default`, a generated key file, `--from` and `--key-file` on
`history`, `diff` and `restore`, a stable computer id), then the skill
(`842dbdb`: `skills/setup/SKILL.md`, which pre-approves only `folder show`,
confirms before every write and offers "Cancel, change nothing" on every
question) with `folder use-default --no-copy`. Their trailers name Fable 5.2,
though the entry below named an Opus 5.5 implementer for the core.
Reviews, all by reviewers (Fable 5.2, read-only, scratch folders): the earlier
fix commit `8a60a38`, the history folder code, and the skill with its docs.
What they showed, as the decision rows record it. Reproduced: restoring a
version from a computer that tracks `notes/`, `keybindings.json` and
`themes/` onto one that tracks only `settings.json` left all three untouched
with a reason that was untrue, which is the new-computer case itself, and
`restore --from` skipped the restore policy altogether (row 27); a hook that
sources `hooks/.env` and appends to a log under `hooks/` put both into every
version (row 27); a copy of the tool folder (Migration Assistant, a disk
clone) made two computers save into one subfolder with interleaved version
numbers and retention pruning across both (row 29). Reproduced by the check
of the first fix round: a half-filled subfolder blocked every retry with
`--encrypt`; `folder use` dropped a saved
passphrase, the only thing that opened the versions left behind; and
`restore --exact` deleted files in a marketplace clone and under `debug/`
through a symlinked folder while holding back the write to the same place
(older than this work) (row 30). Row 28 records that one plain file added to
a shared history made `folder scan` call it not encrypted and `restore
--from` then wrote its `settings.json` with no warning. Read only, not run:
Windows alternate data stream names such as `history.jsonl::$DATA` passed
every name rule (row 30, item 6).
Fix rounds (implementers Opus 5.5, separate worktrees, combined by
cherry-pick, a failing test first; each brief named the commit to reset to,
because the worktree tool branches from `main`). Round 1 (the first three
reviews): `d19698b` copied tool folder guard and machine fingerprint
(`machine_identity.py`, `machine_binding.py`); `ae0cc60` fourteen folder
fixes (`--from` applies the restore policy, a switch keeps what opens
versions, a damaged source version stops it, an unwritable folder gives one
line); `c9eb5a3` restore member policy, undo, delete gate, references and
installer signals (only SIGKILL, SIGTERM, SIGINT, SIGHUP count as an
interrupted start hook); `b58ba24` an import the merge dropped; `c2e53a5` the
skill and docs made true to the code, with tests that take every command,
flag, JSON key and message from the skill's text and run it against the real
CLI in a scratch world (`tests/test_setup_skill_commands.py`,
`test_setup_skill_messages.py`). The detail moved from the README to the new
`HISTORY-FOLDER.md`; README is 554 lines. The trailer of that commit names
Opus 5.5 though the rewrite was planned as Sonnet 5.5 work; the trailer is
followed. Fix check by two
reviewers (Fable 5.2), then round 2: `7136981` restore side (redirects in
prose, an undo that cannot finish, Windows `:` and device names, deletes
through symlinks) and `8d676c0` folder side (a failed switch removes exactly
what it wrote with `rmdir`, never a recursive delete; a copy of the old
config is kept before a passphrase is dropped; `--from` reading). Final check
by two reviewers (Fable 5.2), then round 3 folder side `6489c51` (leftovers
and the key file of a failed first switch, every old config copy read for
keys, `folder scan` gives a `parent_hint`). Round 3 restore side, `ee37323`,
answers the one HIGH finding of the final check (U1: a delete that
`restore --exact` refused or failed stayed in the backup, so undo reported
false conflicts, `undo --force` could write through a symlink onto
`debug/latest`, or undo could never finish) with `claude_cfg/delete_gate.py`
and `BackupManager.keep_only_done_deletes`; it was finished on its own branch
this day and was not on the integration branch when the session ended. It
was cherry-picked on 2026-12-01 as `1ffcba0`; that step, its final check and
the merge are in the next entry. Stopping rule agreed with the owner: medium
or higher gets fixed, low gets a ticket, no further full review rounds.
Proof: on the integration branch at `6489c51`, `1405 passed in 102.45s`
(the entry below ended at `750 passed in 20.49s`). On the side branch at
`ee37323` (base `8d676c0`), `1417 passed`. No source records how many tests
fail when a fix is switched off, so no such count is quoted.
Honest limits, which is why this is partial. Nothing was run on Windows: the
Windows name rules and the machine identifier read (`MachineGuid`) are
exercised only by tests that fake the platform. The setup
skill was never run live in a real Claude Code session by the owner; its
commands are run by tests (`tests/test_setup_skill_*.py`) against a fake
home. The owner's interactive restore test from the entry below is still
unfinished. At the end of the session the work was on the integration branch
`worktree-agent-a811d4513149bf0be` only: not on `feat/hardening-and-coverage`,
not pushed, CI not run on it, Python 3.9 not run locally on the new code.
Decision rows 27 to 30 were made by Claude and reported to the owner, who
had not answered them. Findings left unfixed on purpose are tickets, not
fixes: the MEDIUM ones are
`a-restore-that-cannot-write-one-file-stops-half-way-and-the-backup-still-lists-the-files-it-never-wrote.md`
(the backup of a restore that cannot write a file still lists files it never
wrote, so plain `undo` needs `--force`),
`a-version-holding-one-name-windows-cannot-hold-is-refused-as-a-whole-on-windows.md`,
`going-back-to-a-chosen-folder-after-use-default-no-copy-is-refused-for-good.md`
and `folder-use-stops-on-one-damaged-version-with-no-way-to-skip-it.md`. Open
LOW tickets worth reading first: `key-file-access-is-not-checked-at-all-on-windows.md`,
`the-windows-machine-guid-read-has-never-run-on-windows.md` and
`undo-still-stops-half-way-when-putting-a-saved-file-back-is-refused-as-unsafe.md`.
Tickets opened: 45 new files in `docs/tickets/` since the entry below, from
the reviews, the checks and a last batch filed on 2026-12-01 (Sonnet 5.5, with
`devlog:tickets`). Closed: `last-fix-passes-not-independently-reviewed.md`
(closed 2026-12-01 as fully covered by these reviews),
`a-member-named-with-an-alternate-data-stream-is-not-matched-by-the-exclusion-filter-on-windows.md`
(`7136981`, never run on Windows),
`folder-scan-marks-another-computers-subfolder-as-this-computer-on-a-copied-tool-folder.md`
and
`use-default-no-copy-does-not-find-the-key-for-encrypted-versions-already-in-the-default-folder.md`
(both `8d676c0`), and
`undo-stops-when-claude-code-refreshed-a-restored-marketplace-file.md`
(`8a60a38`). Decision rows 23 to 30 (23 to 25 the owner's, 26 to 30 Claude's, citing
this entry). Release line unchanged: carriers at 0.3.0, latest tag `v0.2.0`.
Files, from `git diff --stat 71755b6..1ffcba0` (150 files, 14482 insertions,
394 deletions; 55 of them are the three commits of the entry below): 36 new
modules in `claude_cfg/`, among them `history_folder_manager.py`,
`folder_switch_guard.py`, `switch_leftovers.py`, `reading_keys.py`,
`machine_identity.py`, `machine_binding.py`, `restore_member_policy.py`,
`delete_gate.py`, `volatile_values.py` and `cli/folder_commands.py`; 56 new
test files (62 touched), among them `test_copied_tool_folder.py`,
`test_refused_delete_backup.py` and the `test_setup_skill_*` files;
`skills/setup/SKILL.md` (92 lines); new `HISTORY-FOLDER.md` (105 lines);
README, SECURITY.md, PORTABILITY.md. In the main checkout, uncommitted:
`docs/DECISIONS.md`, `docs/PROGRESS.md`, `CHANGELOG.md` and the tickets.

**2026-11-29: Independent review of the 0.3.0 fix passes, all eight findings fixed and combined on one branch; setup feature researched and decided; release held for it (review + code + tests + research, no spend beyond tokens). 🟡 PARTIAL [0.3.0]**
Follows the entry below. The owner asked to finish everything and make the
plugin fit to publish. CI on `71755b6` passed on 15 of 15 jobs. A reviewer
(Fable 5.2, read-only, scratch folders) read the three fix passes of
2026-11-25 that had never been independently reviewed, plus commit `2309a20`:
no data loss in the ordinary save, restore and undo flow, nothing rated must
fix, eight real defects (seven reproduced, one read) and eight minor ones.
Decision row 22: all eight are fixed before release. Three implementers
(Opus 5.5) worked in separate worktrees, each writing a failing test first:
(1) the owner's own first real `/config-history:restore` showed
`plugins/known_marketplaces.json` in the preview although only its
`lastUpdated` had changed, and menus with no way to restore nothing; fixed by
a new `claude_cfg/volatile_values.py` used by the restore plan, and a "Cancel,
restore nothing" choice on every question of the restore skill (the owner
chose "every question"); `627 passed` to `650 passed`. (2) Tool safety:
snapshot members not in normal form (`./x`, `a//b`) are refused and a restore
destination that the exclusion filter excludes is refused; snapshot-derived
text is cleaned before printing; nothing under `permissions` in a settings
file is a source of references and a reference never adds `*.jsonl`, `*.log`,
`stats-cache.json`, `settings.local.json` or `.claude.json*`; the file mode is
stored in the zip entry and a re-created script gets its execute bit back;
piped output is no longer hard-wrapped at 80 columns; the slug in a version's
file name is capped; `627 passed` to `689 passed`. (3) Plugin and undo: the
installer runs `python -I -m claude_cfg --version` in a new environment before
switching to it and the start hook rebuilds a broken one under the existing
lock and back-off (a timeout is not "broken"); one place for the "backend
library missing" wording, with a plugin message that names the pip extra;
`undo` reverts only the most recent restore and needs `--earlier` to go
further back; two text corrections; `627 passed` to `665 passed`. All three
had started from `main` by mistake (the worktree tool branches from the
default branch) and reset to `71755b6` before editing. Combined by cherry-pick
with no conflicts as `a51bb83`, `964ec5d`, `901e74f` on the branch
`worktree-agent-a811d4513149bf0be`: `750 passed in 20.49s` on Python 3.12.
Honest limits, which is why this is partial: the combined fix pass is being
verified by the reviewer (Fable 5.2) and had not reported when this entry was
written; Python 3.9 was not run on the new code (parsed for 3.9 only); the
fixes are not on `feat/hardening-and-coverage` yet and not pushed; the owner's
interactive restore test got as far as the file question (the silent save at
session end and the version list were seen: version 2 at 21:43, `CLAUDE.md`
changed) and its remaining steps (confirm, restore, undo, change notice) are
not reported back yet. A verifier (Opus 5.5) could not run restore and undo in
headless sessions: Claude Code is not signed in under a scratch
`CLAUDE_CONFIG_DIR` (`Not logged in`), and it was told never to use the real
one; it did see the SessionStart hook fire and build the environment in a
not-signed-in session.
Setup feature: the owner asked to choose where the history is saved (a Google
Drive folder, for backup) and to restore settings on a new PC from that
folder, "some sort of init". Three research passes before any design: the
code (Sonnet 5.5, scratch runs): the automatic history can already be pointed
elsewhere through `config set local.path`, a second machine can list and
restore, but `init` is prompt-only, a missing folder is silently created, a
machine with its own settings saves on top of another's history, a 0-byte zip
fails with a raw `BadZipFile`, and there is no keychain support; Claude Code's
plugin docs (claude-code-guide): `userConfig` with a `directory` type exists
and reaches hooks as `CLAUDE_PLUGIN_OPTION_<KEY>`, there is no install or
first-run event and a hook cannot prompt; cloud folders (Sonnet 5.5, vendor
pages): reads of files that are not downloaded trigger a download and fail
offline, no vendor guarantees an upload before sleep, permission bits are not
documented as kept, and vendors warn against live rewritten databases, which a
write-once format is not. The owner chose a guided `/config-history:setup`
skill with one history per computer in the chosen folder (row 23), a
generated key file for encryption (row 24), and to hold 0.3.0 until the
feature is built and reviewed (row 25); earlier the same day: cut and tag
after checks pass, switch the owner's install to GitHub after the merge, merge
the two Dependabot pull requests after the release. An implementer (Opus 5.5)
is building the command line core on top of `901e74f`; the skill and the docs
follow. Tickets filed for findings not fixed in this release:
`restore-expands-a-literal-home-variable-inside-saved-files.md`,
`pull-records-hashes-of-files-it-did-not-write.md`,
`sftp-upload-is-not-written-to-a-temporary-name.md`,
`gist-backend-shows-a-keyerror-on-a-failed-first-upload.md`,
`undo-leaves-an-emptied-folder-behind.md`,
`undo-stops-when-claude-code-refreshed-a-restored-marketplace-file.md`,
`windows-short-names-not-checked-against-the-exclusion-filter.md`. Decision
rows 22 to 25. Release line unchanged: carriers at 0.3.0, latest tag
`v0.2.0`. Files: the three commits touch 55 files (`git diff 71755b6 901e74f
--stat`); in the main checkout `docs/DECISIONS.md`, `docs/PROGRESS.md` and the
seven tickets, uncommitted.

**2026-11-29: Plugin installed on the owner's machine from this checkout; first version saved; setup notice seen on screen in an interactive session (install + check, no code change, no spend). 🟡 PARTIAL**
Follows the two entries below. After the rename the owner asked how to
"initialize" the plugin (there is no such step) and pasted the first install
command into the chat; Claude ran it and also the second one, which the owner
had not typed, and said so with the undo command. `claude plugin marketplace
add /Users/amitraz/Projects/Utilities/claude-cfg` printed `Successfully added
marketplace: config-history (declared in user settings)`, and the `razamit`
marketplace still reads `GitHub (razamit/PromotionVideoEngine)`. `claude
plugin install config-history@config-history` printed `Successfully installed
plugin`, and `claude plugin list` shows it `enabled`, version 0.3.0, read from
this folder, with `cartoon-shorts@razamit` still `enabled`. The owner then
started a new interactive session and pasted what it showed:
`SessionStart:startup says: config-history is setting up for first use (about
a minute). Your config history starts when it finishes.` That is the first
time a notice from this plugin was seen on screen in an interactive session.
On disk afterwards: `~/.claude/plugins/data/config-history-config-history/`
holds `install-marker.json` and `install.log`, whose last line is
`[2026-11-29 21:22:33] install finished`; `~/.claude-cfg/history/` exists;
`config-history history` lists `1 ... (today 21:22) ... first version`; and
`config-history status` says `Local changes: none.` Still not seen in an
interactive session, which is why this is partial: the change notice at a
start that finds a change, the save at session end, the guided restore and
undo. A verifier (Opus 5.5) is checking the last three in headless sessions
against a scratch config, and a reviewer (Fable 5.2) is reading the fix passes
that were never independently reviewed; neither had reported when this entry
was written. Ticket updated:
`docs/tickets/plugin-not-tried-in-an-interactive-session.md`. Also removed an
empty, untracked folder named `'` from the repository root. Files:
`docs/PROGRESS.md`, that ticket.

**2026-11-29: Marketplace renamed from `razamit` to `config-history`, after a scratch test showed the shared name replaces the cartoon-shorts marketplace (manifest + docs + tests, no spend). ✅ DONE [0.3.0]**
Follows the entry below. The owner asked why a shared marketplace name is a
problem when "all my plugins use the same marketplace name". They do not: on
the owner's machine `cast2skill` and `audio-transcriber` each use a
marketplace named after the plugin, and only cartoon-shorts uses `razamit`
(from `razamit/PromotionVideoEngine`). The collision was then tried in a
scratch `CLAUDE_CONFIG_DIR` on Claude Code 2.1.332, with both marketplaces
added as folders (deleted afterwards; the real config was checked after and
still shows `cartoon-shorts@razamit ... enabled`). The second
`marketplace add` was accepted and replaced the first (`Marketplace 'razamit'
was already added from ... and now points at ...`); `claude plugin list` then
showed `cartoon-shorts@razamit ... failed to load, Error: Plugin
cartoon-shorts not found in marketplace razamit`, and a fresh install of it
failed with the same error. The owner chose to name this marketplace
`config-history` (decision row 21, which supersedes the marketplace-name part
of row 16). Changed: the `name` in `.claude-plugin/marketplace.json`; the
install and uninstall lines in `README.md` (now
`config-history@config-history` and `marketplace remove config-history`); the
install line of the existing plugin bullet in `CHANGELOG.md` (no new bullet:
the plugin is unreleased and that bullet already announces it); the name
assertion in `tests/test_plugin_manifest.py`; and the sample data folder name
in `tests/test_plugins_folder.py`, which follows `<plugin>-<marketplace>`.
The tool's code does not depend on the marketplace name. Proof:
`.venv/bin/python -m pytest -q` ends `627 passed in 20.69s`;
`git grep -n "@razamit" -- . ':!docs'` prints nothing. Honest limits: the
renamed marketplace was not itself added and installed in a scratch folder
after the rename (the test before the rename showed the plugin installs and
loads from this checkout); `marketplace add razamit/config-history` from
GitHub still cannot work until PR 8 is merged
(`docs/tickets/install-command-names-a-repo-that-does-not-exist-yet.md`,
unchanged). Closed:
`docs/tickets/marketplace-name-razamit-is-already-used-by-the-cartoon-shorts-marketplace.md`.
Release line unchanged: carriers at 0.3.0, latest tag `v0.2.0`. Files: the
five named above, `docs/DECISIONS.md`, `docs/PROGRESS.md`, the ticket.

**2026-11-29: Checked whether the plugin is installed on the owner's machine (it is not) and replayed its hooks in a scratch sandbox (check only, no code change, no spend). ✅ DONE**
The owner asked whether "this" is installed and working, and whether a change
to `settings.json` pops a notice. Installed: no. `claude plugin list` has no
`config-history` entry, `~/.claude/settings.json` has no hook or
`enabledPlugins` line for it, neither `claude-cfg` nor `config-history` is on
PATH, and `~/.claude-cfg` holds only a `config.json` and two backup folders
from 2026-06-09, with no `history/`. So nothing is recording the owner's real
config today. Working: yes, in a sandbox. The real launcher
(`scripts/config-history-hook.sh`) was run by hand with `CLAUDE_PLUGIN_ROOT`
at this checkout and `CLAUDE_PLUGIN_DATA`, `CLAUDE_CFG_HOME` and
`CLAUDE_CONFIG_DIR` in the session scratchpad (deleted afterwards). First
start printed `config-history is setting up for first use (about a minute)`,
the background build installed `claude-cfg-0.3.0` with `typer-0.23.2` and
ended `install finished`, and version 1 (`first version`) was saved. Then:
start with nothing changed printed nothing; `settings.json` changed, then
`end`, printed nothing and saved version 2; the next start printed nothing;
`settings.json` changed between sessions, then start, printed
`{"systemMessage": "config-history: saved version 3 (1 file changed:
settings.json). To go back, type /config-history:restore"}`. So the notice
appears only when a session start finds a change. A change made during a
session is saved silently at session end and is never announced. Honest
limits: this was the hook run from a shell, not Claude Code loading the
plugin, so the on-screen look of the notice and the real SessionEnd timing
are still unseen
(`docs/tickets/plugin-not-tried-in-an-interactive-session.md`, unchanged).
Found on the way: the marketplace name `razamit` is already registered on
this machine for `razamit/PromotionVideoEngine` (cartoon-shorts), so the
README's install lines meet a marketplace of the same name; what Claude Code
does then was not tried. New ticket:
`docs/tickets/marketplace-name-razamit-is-already-used-by-the-cartoon-shorts-marketplace.md`.
Second sandbox run, with a copy of the owner's `~/.claude-cfg/config.json`
from 2026-06-09 (`"storage": "local"`, path in Google Drive, no `autosave`
section) and a copy of that Drive folder: the plugin saved nothing at start
or end, and every start printed two lines, `config-history: no version of
your settings is saved yet. Save one with: /config-history:history save` and
`config-history: version 2 from Amit_Lenovo_2 (2026-06-09 19:30 UTC) is newer
than this machine's last sync. Run /config-history:restore to get it.` That
is the documented behaviour for a 0.2 config (README, "What `init` changes"
and upgrade note 4: a saved 0.2 config is not the automatic local history, so
auto-save stays off), so no ticket. It does mean that on this machine the
plugin records nothing until that file is moved aside or auto-save is turned
on, and it would keep pointing at a restore of a June snapshot taken on
another computer. The owner chose to try the plugin in one session with
`claude --plugin-dir` and to keep the notice behaviour as it is. On the
owner's choice the June file was renamed to
`~/.claude-cfg/config.json.june-2026` (renaming it back undoes it; the Drive
folder was not touched), so the test session starts from the automatic local
history. The test session itself has not been run yet.
Also seen, not filed: this checkout's `.venv` has a dead interpreter path
(`/Users/amitraz/Projects/claude-cfg/.venv/bin/python`, from before the
folder moved under `Utilities/`); it is untracked and local. Files:
`docs/PROGRESS.md`, the new ticket.

**2026-11-25: CI green on all 15 jobs for the first time; two real bugs found by the first run on Windows (code + tests + CI config, no spend). ✅ DONE [0.3.0]**
Continues the entry below, which ended with the result unknown. After the
workflow fix, run 45671706290 ran the tests everywhere and was red on every
job: Linux `4 failed, 618 passed, 2 skipped`, macOS `5 failed, 619 passed`,
Windows `29 failed, 567 passed, 16 skipped` (30 failed on Python 3.13), and
macOS 3.9 dead in setup (the x64 build of 3.9 cannot load its libraries on the
arm64 runner). The owner chose to fix all of it, Windows included, and allowed
fix commits to be pushed to the pull request branch. An implementer (Opus 5.5)
classified every failure and needed 2 pushes of a budget of 4. Real bugs in
the tool, both fixed in `2309a20`: (1) on Windows a script that
`settings.json` names by its full path was never added to a snapshot, because
the scan read the raw JSON, where backslashes are doubled, and the pattern did
not match them, so a restore elsewhere pointed at a missing file
(`claude_cfg/tracked_files.py`; new regression test in `tests/test_core.py`
that fails without the fix on every system); this scan exists since 0.2.0, so
it gets a line under Fixed in `CHANGELOG.md`; (2) on Windows with Python 3.13
or later the plugin bootstrap stopped treating `CLAUDE_CFG_HOME=/srv/x` as
absolute and fell back to `~/.claude-cfg` while the wrapper still read
`/srv/x`, so the user would have seen "still setting up"
(`scripts/config_history_state.py`, now `posixpath.isabs`; the plugin is
unreleased, so no changelog line). Test assumptions fixed (`985bf02`,
`cf29135`): Typer forces coloured help when `GITHUB_ACTIONS` is set, so four
help tests failed everywhere, fixed once by an autouse fixture in
`tests/conftest.py`; one test asserted the runner's full host name where the
tool caps machine names at 40 characters on purpose; the Windows ones were
hard-coded `/` in expected paths, an unescaped Windows path used as a regex, a
fake environment with `bin/python` where the bootstrap correctly uses
`Scripts\python.exe`, and a backslash path pasted into a JSON string; and
Typer 0.29 prints `[message]` where 0.23 prints `[MESSAGE]`, which appeared
only after the first push. Six tests are now skipped on Windows with a stated
reason (four need `/bin/sh` or the executable bit, two check mode 0o600). CI
config (`cc1b039`): macOS 3.9 runs on `macos-15-intel`; the label was checked
against the `actions/runner-images` README and GitHub's hosted-runner page,
not taken from memory. Proof: run 45678849145 on head `cf29135`, 15 of 15 jobs
pass: Linux `625 passed, 2 skipped`, macOS `627 passed`, Windows
`593 passed, 22 skipped`; locally `627 passed in 20.92s` on Python 3.12 and
`627 passed in 10.90s` on 3.9.6 (624 plus 3 new tests); the pull request
reads MERGEABLE, CLEAN. Honest limits: Windows still never runs the launcher
or the wrapper, since 16 of its 22 skips are `tests/test_plugin_shell.py`
(`docs/tickets/plugin-launcher-untested-on-windows-and-linux.md`, updated; the
Linux half of that ticket is now covered by CI); the two code fixes were read
by the planner and not independently reviewed; the four fix commits carry no
log entry of their own because Windows could only be checked by pushing, so
this commit carries the record. New tickets:
`docs/tickets/ci-tests-newest-typer-while-the-plugin-installs-a-pinned-one.md`,
`docs/tickets/drive-less-tool-home-on-windows-accepted-by-the-plugin-and-refused-by-the-tool.md`.
Decision row 20. Release line unchanged: carriers at 0.3.0, latest tag
`v0.2.0`. Files: commits `2309a20`, `985bf02`, `cc1b039`, `cf29135` touch
`.github/workflows/ci.yml`, `claude_cfg/tracked_files.py`,
`scripts/config_history_state.py`, `tests/conftest.py`,
`tests/mcp_fixtures.py`, `tests/plugin_fakes.py` and
`tests/test_backup_undo.py`, `test_claude_config_dir.py`, `test_core.py`,
`test_mcp_capture_plan.py`, `test_path_matching.py`,
`test_plugin_bootstrap.py`, `test_plugin_shell.py`, `test_restore_plan.py`,
`test_session_hook.py`, `test_status_hook.py`; this commit adds
`CHANGELOG.md`, `docs/PROGRESS.md`, `docs/DECISIONS.md`, the two new tickets
and the updated launcher ticket.

**2026-11-25: Pull request #8 opened against `main`; CI workflow fixed so the Linux 3.9 job can start (CI config only, no code). 🟡 PARTIAL**
Trigger: the owner asked for the pull request so CI would run on the 0.3.0
work for the first time. The first run (45671228537) failed before any test
ran: "The version '3.9' with architecture 'x64' was not found for Ubuntu
26.04." `ubuntu-latest` is now Ubuntu 26.04, `actions/python-versions` lists
3.9.25 for Linux 22.04 and 24.04 only, and the matrix's default fail-fast
cancelled the other 14 jobs ("The strategy configuration was canceled because
test.ubuntu-latest_3_9 failed"), so that run says nothing about the code on
any platform. Fix, chosen by the owner over dropping 3.9 on Linux: the Linux
3.9 job runs on `ubuntu-24.04`, every other job stays where it was, and
`fail-fast` is off so one job cannot cancel the rest. Proof so far: the
workflow parses and its strategy block holds one exclude
(`ubuntu-latest` + 3.9) and two includes (`ubuntu-24.04` + 3.9, and the
existing macOS x64 one); `git merge-tree origin/main HEAD` still exits 0.
Not known when this entry was written: the result of the run this commit
starts. It is the first time the suite runs on Linux and Windows at all
(`docs/tickets/plugin-launcher-untested-on-windows-and-linux.md`), so
failures there would be new information, not a regression. The next entry
records what it showed. Files: `.github/workflows/ci.yml`, this file.

**2026-11-25: GitHub repository renamed to `razamit/config-history` (docs only in the repo, one change on GitHub, no code). ✅ DONE.**
Carries out decision row 16. The easy-flow commit `700ed85` was pushed while
the repository was still `razamit/claude-cfg`; the rename in GitHub's settings
did not take effect twice (the API kept returning the old name and "Could not
resolve" for the new one), so the owner asked for it to be done from here with
`gh repo rename config-history -R razamit/claude-cfg --yes`. Proof:
`gh repo view razamit/config-history` returns
`{"nameWithOwner":"razamit/config-history","url":"https://github.com/razamit/config-history","visibility":"PUBLIC"}`;
`origin` now reads `https://github.com/razamit/config-history.git` and
`git fetch` leaves the branch in sync at `700ed85`; `git ls-remote` on the old
URL returns the same head, so the redirect works; the CI badge URL answers 200.
Not done and not claimed: the install command in the README still cannot work,
because `.claude-plugin/marketplace.json` is on this branch and missing from
`main` (404). That check waits for the merge and keeps
`docs/tickets/install-command-names-a-repo-that-does-not-exist-yet.md` open
(updated). The owner also decided to keep the `history` skill's exact
pre-approved commands after the live test (decision row 19; no file changed by
it). Files: `docs/PROGRESS.md`, `docs/DECISIONS.md`, the ticket above.

**2026-11-25: Easy flow for the `config-history` plugin: one guided restore command, three skills, plain history, local times, single-file restore (offline, code + tests + docs, no spend). 🟡 PARTIAL [0.3.0]**
Trigger: the owner's bar for a newly installed plugin, "it should be super easy
or it won't work", and the choice "Essentials + extras" from the options laid
out. Done: `/config-history:restore` with no arguments is the one command to
remember (lists versions, takes a number or words such as "yesterday",
previews, offers only some files, confirms in the conversation, restores, says
to restart and how to undo); three skills replace six (`restore`, `undo`,
`history`; `save`, `diff` and `status` are deleted), and `history` is the one
skill Claude may start by itself. The CLI gained `restore --only <path>`, a
`history` alias with `--limit` and a three-column list (Version, When, What
changed), times in the local zone with a relative phrase, and messages that
under the plugin name tell the user something they can do. Repo URLs outside
`docs/` now read `razamit/config-history`. An independent review (Fable 5.2)
of the build raised 9 findings, 3 of them important: wildcard pre-approvals in
the model-invocable skill, `--only` swallowing `--dry-run` so a pre-approved
dry run became a real restore (reproduced), and the permission prompt as the
only confirmation. A fix pass (implementer, Opus 5.5) answered findings A to H
plus two from the planner's run, each with a regression test; the new tests
for a created file in a partial undo and for `skills/demo` against
`skills/demo-old/` passed without a code change. Finding I (the remote) is the
owner's and is ticketed. Proof: `624 passed in 20.05s` on Python 3.12 and
`624 passed in 10.99s` on Python 3.9.6, up from `523 passed` at the last entry
(`590` after the build, before the fix pass); `claude plugin validate .` prints
"Validation passed with warnings" (`ICON_MISSING` only); no em dash outside
`docs/`; `git grep -n "razamit/claude-cfg" -- . ':!docs'` prints nothing. A
throwaway-home run under the plugin name after the fix pass: a save printed
"Version 1 saved just now (today 19:34), 2 files, 0.8 KB" with no encryption
notice; `history` printed the three-column table with a label as
`"after model change" (saved by you)`;
`restore --point 1 --only settings.json --only --dry-run` exited 1 with
"--only needs a path after it, but got '--dry-run', which looks like an
option. Nothing was restored." and the same file checksum before and after;
`restore --dry-run --point 1 --only settings.json` printed the plan and
"Dry run: nothing was written."; the real partial restore reported
"0 created, 1 overwritten" and "Type `/config-history:undo` to revert this
restore"; `undo` put the file back byte for byte. Five headless sessions the
owner approved (Claude Code 2.1.332, Haiku, default permission mode, the real
`~/.claude` login, tool data in a scratch folder deleted afterwards): a
throwaway probe skill with the rule `Bash(echo probe *)` ran `echo probe plain`
and was refused for `"$(...)"`, bare `$(...)`, backticks and `; other-command`,
so substitution under a wildcard rule does not run unprompted
(`docs/tickets/command-substitution-under-wildcard-allow-rules-not-tested-live.md`,
filed and closed today); the plugin registered its three skills; asked "what
changed in my settings?" with no command, Claude's first call was the
`config-history:history` skill, which Claude Code then held for the user's
approval (a skill Claude starts by itself asks once; `README.md` now says so);
typed as `/config-history:history ...`, it ran `config-history history` and
`config-history status` with no permission denial. Remains, and why this is
partial: the guided restore flow and its confirmation in the conversation,
`/config-history:undo`, the on-screen notice and the save at session end have
not been seen in a real session and are skill text and tests on that text
(`docs/tickets/plugin-not-tried-in-an-interactive-session.md`, updated twice);
the fix pass was not independently reviewed
(`docs/tickets/last-fix-passes-not-independently-reviewed.md`, updated); the
repository is not renamed on GitHub yet, so the README's install command does
not resolve and `CHANGELOG.md` says "was renamed" ahead of the fact
(`docs/tickets/install-command-names-a-repo-that-does-not-exist-yet.md`); a
few sync-backend messages still name a command the user cannot type
(`docs/tickets/some-plugin-hints-still-name-commands-the-user-cannot-type.md`);
no view of what changed inside a file
(`docs/tickets/no-line-by-line-view-of-what-changed-inside-a-file.md`, open
question 4). Changelog: the bullets for this work are already under
`## [Unreleased]` in `CHANGELOG.md`, written with the code. Release line
unchanged: carriers at 0.3.0, latest tag `v0.2.0`. Not committed at the time
of writing. Files (53 paths): 26 under `claude_cfg/` (new: `change_summary.py`,
`restore_selection.py`, `time_display.py`, `cli/history_output.py`; changed:
`backup_manager.py`, `command_wording.py`, `core.py`, `errors.py`,
`passphrase.py`, `program_name.py`, `pull_manager.py`, `pull_summary.py`,
`restore_plan.py`, `session_hook_lines.py`, `session_hook_manager.py`,
`snapshot_selection.py`, `snapshot_store.py`, `undo_manager.py`, and in `cli/`
`app.py`, `autosave_commands.py`, `mcp_prompts.py`, `output.py`,
`restore_commands.py`, `restore_output.py`, `snapshot_commands.py`,
`status_output.py`); 7 under `tests/` (new: `test_command_hints.py`,
`test_history_list.py`, `test_partial_restore.py`, `test_time_display.py`;
changed: `test_local_wording.py`, `test_plugin_manifest.py`,
`test_session_hook.py`); `skills/history/SKILL.md` and
`skills/restore/SKILL.md` changed, `skills/save/SKILL.md`,
`skills/diff/SKILL.md` and `skills/status/SKILL.md` deleted; `README.md`,
`CHANGELOG.md`, `CONTRIBUTING.md`, `SECURITY.md`, `pyproject.toml`,
`.claude-plugin/plugin.json`, `.github/ISSUE_TEMPLATE/config.yml`; and under
`docs/` this file, `DECISIONS.md`, four new tickets and two updated ones.
Decision rows 15 to 18.

**2026-11-25: Devlog system adopted (docs only, no code change). ✅ DONE.**
Scaffolded `docs/PROGRESS.md`, `docs/DECISIONS.md`, `docs/tickets/` and
`docs/RELEASES.md`, and created `CLAUDE.md` with the devlog block. The existing
`CHANGELOG.md` was left as it is. The two entries below, decision rows 2 to 14
and the eight tickets were written in the same session that did the work, after
its three commits (`0fc294b`, `1bbbd01`, `461efef`), so those commits do not
contain their own log entries; this commit carries them. State at wrap: branch
`feat/hardening-and-coverage` is pushed after this commit and not merged, so
the plugin is not published. `origin/main` is 10 commits ahead of the branch
base (dependabot bumps to `.github/workflows/ci.yml` and `release.yml`) and
`git merge-tree` reports a clean merge. CI has not run on any of this work,
because it starts only on pull requests and pushes to `main`. Suite at wrap:
`523 passed` on Python 3.12. Release line: canonical version 0.3.0, the three
carriers agree, latest tag `v0.2.0`, two entries unreleased; the carriers are
ahead of the tag on purpose (decision row 2). Decision row 1. From here
on, every session that changes files ends with a session-wrap: evidence summary
verified against the diff, then a progress entry, decision rows, and a ticket
sweep, then the commit.

**2026-11-25: `config-history` plugin for Claude Code, with zero-setup local history and auto-save (offline, code + tests + docs; one PyPI download per install). 🟡 PARTIAL [0.3.0]**
Trigger: the owner wants to publish the tool for people whose settings change
and who want to go back, and asked whether a plugin could alert on changes.
Done: the repo root is now a plugin (`.claude-plugin/plugin.json`,
`.claude-plugin/marketplace.json`, `hooks/hooks.json`, `scripts/`, `bin/`,
`skills/`). A session-start and a session-end hook call a POSIX `sh` launcher
that finds Python 3.9 or later and runs a stdlib-only bootstrap, which keeps a
private virtual environment in the plugin data folder and runs
`python -m claude_cfg session-hook start|end`. The package gained a default
local history (`default_history.py`), auto-save with retention of 50 automatic
versions (`autosave_manager.py`, `snapshot_retention.py`), `save` and `restore`
aliases, `CLAUDE_CFG_HOME`, Python 3.9 support and version 0.3.0. Proof:
`523 passed` on Python 3.12 and `523 passed` on the system Python 3.9.6;
`claude plugin validate .` prints "Validation passed" with one `ICON_MISSING`
warning; a throwaway-home run on 3.9.6 with the data folder at
`~/.claude/plugins/data/` saved a first version of 5 files with nothing from the
plugin's own environment, stayed silent on a cache-only change, and printed
"config-history: saved version 2 (1 file changed: settings.json). Go back with:
config-history restore --point 1" on a settings change; three headless Claude
Code 2.1.332 sessions with `--plugin-dir` loaded the plugin, registered six
skills, ran `/config-history:status` with no permission denial, and showed the
save notice while the model answered that the notice was not in its context. An
independent review found 5 significant problems (the plugin snapshotting its own
1,462-file environment, a failed update destroying the working environment, the
restore skill pre-approving destructive forms, a Windows line-ending bug, time
budgets that did not nest); all are fixed with regression tests. Remains: an
interactive session and a real restore inside a session
(`docs/tickets/plugin-not-tried-in-an-interactive-session.md`), Windows and
Linux (`docs/tickets/plugin-launcher-untested-on-windows-and-linux.md`), the
icon (`docs/tickets/plugin-has-no-icon.md`), the `network` manifest field on
older Claude Code
(`docs/tickets/manifest-network-field-unchecked-on-older-claude-code.md`), build
tools not pinned (`docs/tickets/plugin-install-build-tools-not-pinned.md`), and
publishing itself (not pushed; open question 1). Commits `1bbbd01` (plugin) and
part of `0fc294b` (package side). Decision rows 9 to 14.

**2026-11-25: Encryption, race-safe index, safe restore with undo, status, wider coverage and MCP sync (offline, code + tests + docs). 🟡 PARTIAL [0.3.0]**
Trigger: a review of the project against Claude Code's `/rewind` found the two
do not overlap, and found six defects in 0.2.0: a comment claiming snapshots
were "safe for public backends" while `settings.json` travels unencrypted, a
`pull` that never removes stale files, a pre-pull backup that copied caches and
`.git` folders with no way to restore it, an unlocked read-modify-write of
`index.json`, missing config files in the tracked list, and no preview before a
pull. Done: passphrase encryption (scrypt + AES-256-GCM, envelope magic
`CCFGENC2`), a passphrase check against existing snapshots, snapshot objects as
the source of truth with `index.json` as a cache, `delete` on every provider,
manifest schema v4 with per-file hashes, `pull --dry-run`, `diff`,
`pull --exact`, backups holding only affected files, `undo`, `status`,
`keybindings.json`, `themes/`, `rules/`, `output-styles/` and `workflows/` in
the defaults, `CLAUDE_CONFIG_DIR` support, opt-in MCP server sync through the
`claude mcp` CLI, `integrate install`, and the CLI split from one 343-line file
into a package. Proof: the suite went from `48 passed` on 0.2.0 to `353 passed`
at the end of this unit; end-to-end runs in throwaway homes covered
encrypted push, a second machine pulling with path rewriting, exact pull, undo,
a planted plaintext snapshot being refused under both names, and a wrong
passphrase being refused. An independent review reproduced 8 significant
problems in the first build (among them: on a case-insensitive disk an exact
pull wrote a file and then deleted it; a plain zip under a `.zip.enc` name
restored with no passphrase) and 2 more in the first fix pass; all were fixed
with regression tests, and the reviewer ran 150 rounds of three concurrent
pushers with no duplicate or lost snapshot. Remains: the second fix pass had no
independent review of its own
(`docs/tickets/last-fix-passes-not-independently-reviewed.md`); S3, R2, SFTP and
Gist and the real `claude mcp` command were exercised with mocks only
(`docs/tickets/remote-backends-and-mcp-cli-exercised-with-mocks-only.md`); an
MCP command that fails during `undo` still marks that part done
(`docs/tickets/undo-marks-mcp-part-done-when-a-command-fails.md`). Commit
`0fc294b`, docs in `461efef`. Decision rows 2 to 8.
