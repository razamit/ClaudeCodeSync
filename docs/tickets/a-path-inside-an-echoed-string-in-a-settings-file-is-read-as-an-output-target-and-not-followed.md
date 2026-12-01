# In a settings file, a path inside a quoted string such as `echo 'saved -> ~/.claude/x.sh'` is read as an output target, because the `>` of the arrow counts as a redirection, and is not followed

Status: OPEN · Priority: LOW · Type: over-skip in a heuristic, reasoned from the code and checked on a copy of the pattern · Cost: none

> Update 2026-11-30 (filed 2026-12-01): the arrow is not the only form. A section at
> the end, "Further redirect forms the reader mishandles", lists the others the code
> shows, in both directions (skipped without a write, and kept despite a write). The
> Symptom and Evidence below are unchanged.

> Noticed on 2026-11-30 during the second fix round and its checks (reviewers:
> Fable 5.2, read-only; implementers: Opus 5.5), not fixed in 0.3.0. Lines are
> as of commit `8d676c0`. The output-target rule came with `7136981`, which
> limited it to settings files so that `CLAUDE.md` keeps a template named after
> an arrow. Related by area:
> `file-reference-pattern-takes-trailing-sentence-punctuation-into-the-path.md`
> and `reference-expansion-drops-only-the-permissions-key-of-settings-so-a-path-fenced-off-elsewhere-is-still-followed.md`.

## Symptom

In `settings.json` and `settings.local.json`, a reference to a file under `~/.claude/`
is skipped when the text just before it ends in a `>` (optionally followed by spaces and
a quote), because that is how a redirection to a file looks. The pattern looks at the
raw text and does not know shell quoting, so a `>` inside a quoted string counts. For
`echo 'saved -> ~/.claude/x.sh'` the arrow's `>` is taken as a redirection and
`x.sh` is not added to the version.

## Evidence

The pattern, `claude_cfg/file_references.py:62-65`:

```
_SHELL_WORD = r"""(?:\\?["'][^"'\\]*\\?["']|[^\s;|&<>()`'"\\]+)"""
_OUTPUT_TARGET_BEFORE = re.compile(
    r"(?:>[|&]?|(?<![\w.-])tee(?:\s+" + _SHELL_WORD + r")*)" + r"""\s*(?:\\?["'])?$"""
)
```

`>[|&]?` has no look-behind, so the `>` of `->` and `=>` matches. It is applied to
the text before each reference, only for a settings file
(`claude_cfg/file_references.py:175-181` `is_output_target`, used at `:226-229`
`_references_in`, with `is_settings_file` at `:262-265`).

Checked with a copy of the two patterns pasted into a stand-alone script, run outside the
project (the project's code and tests were not run):

```
"echo 'saved -> ~/.claude/x.sh'"        True    (read as an output target)
"echo saved >> ~/.claude/log.txt"       True    (the case the rule is for)
"~/.claude/x.sh"                        False
```

The tests cover the arrow only in Markdown, where the rule is off
(`tests/test_reference_output_targets.py:31-32`, the `arrow` and `fat arrow` cases of
the prose test), and the redirections they cover for settings are real ones
(`:54-88`). No test puts an arrow inside a quoted string in a settings file.

## Why it matters

Not as bad as it looks. For the example above the skip is harmless: `echo` only prints
the path, it does not run `x.sh`, so there is nothing a restore on another computer
needs. The over-skip matters only when a quoted string with an arrow right before
`~/.claude/...` is part of a command that does use the file, which is unusual. The
rule errs on the side of not capturing, so the cost is a script that does not travel,
never one that is captured wrongly.

## Scope to decide

- Leave as is: it errs the safe way and the case is unusual.
- OR require that the `>` is not preceded by `-` or `=` (a negative look-behind, `(?<![-=])>`), which would let `->` and `=>` through, and add a settings-file case for it to `tests/test_reference_output_targets.py`.
- OR track quoting for real, which is more machinery than the rule has needed so far.

No code change made by this ticket. It is an observation on the record.

## Further redirect forms the reader mishandles (added 2026-11-30)

Added after the final check of the restore fixes (reviewer: Fable 5.2, read-only),
filed on 2026-12-01. Lines are as of commit `1ffcba0`; `claude_cfg/file_references.py`
has no change between `8d676c0` and `1ffcba0` (`git diff --stat` between them lists only
the test file), so the pattern is still `:62-65`, `is_output_target` `:175-181` and the
look-back `:66-67`. Everything
below is read from the pattern and the code around it, not run: the project's code and
tests were not run in this pass. The title of this ticket names one form (an arrow in
a quoted string); these are the others the code shows. The rule is
`(?:>[|&]?|(?<![\w.-])tee(?:\s+WORD)*)\s*(?:\\?["'])?$`, searched in the up to 256
characters before a reference (`WORD` is `_SHELL_WORD`, `:62`), so a reference is
skipped exactly when the text before it ends in a `>` or in a lowercase `tee` with
optional words, then optional spaces and one optional quote.

Skipped although the command does not write there (the file is not captured):

- A `>` that closes a tag or sits in any quoted text, not only an arrow. `echo "<b>~/.claude/hooks/a.sh</b>"` and `echo '<path>~/.claude/x.sh</path>'` end in `>` right before the reference, so the `>` counts as a redirection.
- A `>` in a settings value that is not a command. The whole settings object, minus `permissions`, is one string (`:290-291`) and the output-target rule is applied to all of it (`:226-230`), so `"statusMessage": "saved > ~/.claude/hooks/a.sh"` is skipped the same way.
- The word `tee` used as an ordinary word. `tee` followed by any run of words and then the reference matches, so `grep -n tee ~/.claude/hooks/a.sh` (the file is read, not written) is skipped. Only the start of the word is checked (`(?<![\w.-])`), not that it is the command being run.

Not skipped although the command writes there (the target can be captured, which is the case the rule exists to prevent):

- A `tee` whose earlier argument holds a backslash. `_SHELL_WORD` (`:62`) does not allow `\` in an unquoted word and not inside quotes, so `tee a\ b ~/.claude/hooks/log.txt` and `tee "a\\b" ~/.claude/hooks/log.txt` end the chain early and the target is kept (a backslash in the JSON text is doubled, which the rule does not handle either).
- A `tee` whose earlier argument is quoted and holds the other kind of quote, such as `tee "it's.log" ~/.claude/hooks/log.txt`: the quoted-word alternative excludes both quote characters inside (`[^"'\\]*`).
- A `tee` whose earlier argument is an unquoted substitution or group. `tee $(mktemp) ~/.claude/hooks/log.txt` and a backtick form stop at `(`, `)` or the backtick, which an unquoted word cannot hold (`:62`). The quoted spelling `"$(mktemp)"` is covered.
- A `tee` more than 256 characters before the reference, since the text searched starts at `reference_start - 256` (`:66-67`, `:180`). `tests/test_reference_output_targets.py:77-83` covers about 150 characters, not the limit.
- A target inside a parameter expansion. `> "${LOG:-~/.claude/hooks/log.txt}"` and `>${LOG:-~/.claude/log.txt}` have `${LOG:-` between the operator and the path, so the text before the reference does not end in `>` (or in `>` and a quote).
- A target named through a variable. `LOG=~/.claude/hooks/log.txt; cmd >> "$LOG"` reads the path after `LOG=`, which is not an operator. The comment at `:60` states that shell variables are not followed, so this one is a known limit, listed here for completeness.
- The PowerShell writers `Tee-Object`, `Out-File`, `Add-Content` and `Set-Content`. The rule has only the `>` family and the lowercase word `tee` followed by whitespace (`:63-65`), so `| Tee-Object -FilePath ~/.claude/hooks/log.txt` is not recognised. `.ps1` and `.psm1` are script extensions the reader follows (`:93`), so a Windows hook is a likely place for one.
- Writes that are not redirections at all, which the rule never looked for: `dd of=`, `cp`, `mv`, `touch`, `sed -i`, `curl -o` and `wget -O` with a target under `~/.claude/`. Listed because the rule's own description (`:23-28`) reads as "a path a command writes its output to"; the code covers only `>` and `tee`.

How much each matters: the skipped-but-read forms cost a script or file that does not
travel to another computer, the same direction as the arrow in the title. The
written-but-not-skipped forms can put a hook's own log under `hooks/` into a version,
the case the rule was written to stop, and that is only so when the target passes
`may_add_by_reference` (a script, a Markdown file, or a file in `hooks/`, `scripts/`
or `bin/`; `.log` and the other denied suffixes still stop it, `:103`).

Scope to decide for this section: the same options as above (leave as is, widen or narrow the pattern, or track shell quoting for real), and whether the written-but-not-skipped forms are worth a pattern change, since the deny list already catches `*.log` and a log with another suffix inside `hooks/` is the case left.

No code change made by this addition. It is an observation on the record.
