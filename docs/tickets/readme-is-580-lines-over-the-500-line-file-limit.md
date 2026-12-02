# `README.md` is 580 lines, over the owner's 500-line limit for a file, and needs splitting into the README plus linked documents

Status: OPEN · Priority: LOW · Type: documentation structure, owner's rule · Cost: none

> Update 2026-11-30: `README.md` is now 554 lines (`wc -l` at 8d676c0, in the
> code worktree), still 54 over the limit. In `c2e53a5` the detail of two
> sections, "Choose where the history is saved" and "Set up a new computer",
> moved to a new `HISTORY-FOLDER.md` (103 lines, `wc -l`), which the README
> links at lines 100 and 106. The README was 580 lines at `842dbdb` and 554 at
> `c2e53a5` and at `8d676c0`, so the net gain from that move is 26 lines. The
> other splits under Scope to decide (the "Sync between machines" section, 284
> lines in the count below) are still open. The new document is one more
> relative link that does not resolve on the PyPI page, see
> `the-source-package-and-the-pypi-page-lack-history-folder-md-and-security-md.md`.

> Reported 2026-11-29 by an implementer: the README is about 580 lines and was 532 before
> the latest feature. The rule is in the owner's global `CLAUDE.md` ("Max 500 lines per
> file. Start splitting at 400 lines."). Counted at commit `842dbdb` in the worktree; the
> main checkout's `README.md` is 530 lines because it does not yet hold the latest commit.
> Related by area: `install-command-names-a-repo-that-does-not-exist-yet.md` (also edits the README).

## Symptom

```
$ wc -l README.md
     580 README.md
$ git show HEAD~3:README.md | wc -l
     532
```

Over the 500-line limit by 80 lines, and past the 400-line "start splitting" mark since before the
latest feature (532 at `HEAD~3`, 580 at `HEAD`, so the setup/folder feature added 48). Every new
feature will push it further.

## Evidence

Headings of level 1 to 3 with their start line, end line and length (counted outside code fences):

```
  1-24   (24)  # claude-cfg
 25-43   (19)  ## Install the plugin
 44-61   (18)  ## What it does
 62-97   (36)  ## Go back to an earlier version
 98-121  (24)  ## Choose where the history is saved
122-135  (14)  ## Set up a new computer
136-170  (35)  ## What the plugin runs
171-176   (6)  ### Turn auto-save off
177-186  (10)  ### Uninstall
187-210  (24)  ## What gets tracked
211-236  (26)  ### Never captured
237-246  (10)  ## Sync between machines (optional)
247-260  (14)  ### Features
261-277  (17)  ### Install the CLI
278-297  (20)  ### Quick start
298-343  (46)  ### Commands
344-363  (20)  ### Backends
364-405  (42)  ### Encryption
406-430  (25)  ### How snapshots are stored
431-461  (31)  ### Restoring safely
462-474  (13)  ### Status
475-498  (24)  ### MCP servers
499-520  (22)  ### Claude Code integration without the plugin
521-544  (24)  ## How this differs from /rewind and from a dotfiles repo
545-556  (12)  ## Upgrading from 0.2 to 0.3
557-571  (15)  ## Development
572-577   (6)  ## Contributing
578-580   (3)  ## License
```

Top-level (`##`) sections, with their subsections folded in:

```
Install the plugin                     19
What it does                           18
Go back to an earlier version          36
Choose where the history is saved      24
Set up a new computer                  14
What the plugin runs (+2 subsections)  51   (136-186)
What gets tracked (+ Never captured)   50   (187-236)
Sync between machines (+ 11 subsections) 284 (237-520)   <- about half the file
How this differs from /rewind ...      24
Upgrading from 0.2 to 0.3              12
Development, Contributing, License     24   (557-580)
Title and introduction                 24
```

The "Sync between machines (optional)" section is 284 of 580 lines. It is also the part for the
`claude-cfg` command line tool, while the earlier sections are for the plugin. The three largest
subsections in it are Commands (46), Encryption (42) and Restoring safely (31).

Things that constrain a split:

- `SECURITY.md:46` links to `README.md#what-the-plugin-runs`.
- `PORTABILITY.md:3` says storage (backends, object names, the index, encryption) "is covered in README.md".
- `README.md` has 17 in-page links of the form `](#...)` (`grep -c "](#" README.md`), several into the Sync subsections.
- `tests/test_plugin_setup_skill.py:204-208` reads `README.md` and requires a table whose rows match
  `^\| \`/config-history:([a-z]+)` for every skill, plus the sentence "The plugin has four skills".
- `pyproject.toml` sets `readme = "README.md"`, so the file is also the PyPI page, where relative links
  to other files in the repository do not resolve unless they are absolute URLs.
- Existing documents next to it: `PORTABILITY.md` (241 lines), `CONTRIBUTING.md` (63), `SECURITY.md` (94), `CHANGELOG.md` (306).

## Why it matters

The rule exists to keep files readable and splittable, and the README is the first file a user opens.
It is not a defect in behaviour. The cost of waiting is that each feature adds a few dozen lines to a file
that already mixes two audiences (plugin users and CLI users).

## Scope to decide

- Move "Sync between machines (optional)" (284 lines) to its own document, such as `docs/sync-and-cli.md`, leaving a short pointer section. The README would fall to about 300 lines.
- OR split it further: Commands, Backends, Encryption and MCP servers into separate documents, which keeps each under 100 lines but adds links.
- OR move only the reference material (Commands 46, Encryption 42, How snapshots are stored 25, Restoring safely 31, Status 13) and keep the guide parts in the README.
- Decide how the links work on PyPI (absolute GitHub URLs or a short README for PyPI) and keep the `#what-the-plugin-runs` anchor, the skills table and the "four skills" sentence in the README, or update the test and `SECURITY.md` with the move.
- Decide whether `PORTABILITY.md`'s statement about storage points at the new document.

No code change made by this ticket. It is an observation on the record.
