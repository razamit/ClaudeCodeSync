# A reference followed by a full stop, such as `~/.claude/scripts/foo.sh.`, is read with the dot in the path and the file is not captured

Status: OPEN · Priority: MEDIUM · Type: defect, reproduced in a scratch folder · Cost: none

> Reported 2026-11-29 by an implementer as: `see scripts/foo.sh.` is read as
> `scripts/foo.sh.`. Differs from that wording in one respect: the pattern only
> matches a path that starts with `~/.claude/`, `${CLAUDE_HOME}/` or the absolute
> Claude folder, so the plain text `see scripts/foo.sh.` is never matched. Related
> by area: `restore-expands-a-literal-home-variable-inside-saved-files.md`.

## Symptom

A tracked file such as `CLAUDE.md` that ends a sentence with a reference
(`Run ~/.claude/scripts/foo.sh.`) captures the path with the final dot. The path
`scripts/foo.sh.` names no file on macOS or Linux, so the script is silently not added
to the snapshot. Nothing is reported, so a user whose only mention of a script ends a
sentence loses it from the saved version without a warning.

## Evidence

The pattern, `claude_cfg/file_references.py:142`:

```
return re.compile(r"(?:" + "|".join(bases) + r")" + _SEPARATORS + r"([\w./\\-]+)", re.IGNORECASE)
```

The capture class `[\w./\\-]+` contains `.`, so a sentence-ending full stop is part of
the capture. The captured text then goes to `_addable_reference`
(`file_references.py:175-195`), which resolves `claude_dir / "scripts/foo.sh."` and
returns None at `:190` (`if not resolved.is_file()`), because that file does not exist.

Run in a scratch folder (`HOME` set to it; the real home was not touched). The folder
held `.claude/scripts/foo.sh`, `.claude/A.md` containing `Run ~/.claude/scripts/foo.sh.`
and `.claude/CLAUDE.md` containing the same sentence plus `(see ${CLAUDE_HOME}/scripts/foo.sh), ok`:

```
$ HOME=<scratch> python3 -c "... f._reference_pattern(d).findall(open(d/'CLAUDE.md').read()) ..."
['scripts/foo.sh.', 'scripts/foo.sh']
$ ... f.expand_referenced_files(['A.md'], d)
['A.md']                       <- scripts/foo.sh is NOT added
$ ... f.expand_referenced_files(['CLAUDE.md'], d)
['CLAUDE.md', 'scripts/foo.sh'] <- added only because the second mention has no dot
```

A closing parenthesis or comma ends the capture correctly (the second match above); only
a trailing `.` is taken in. The same applies to `-` at the end, and a trailing `\` or `/`
(both in the class), which were not run.

On Windows the OS ignores a trailing dot, so `foo.sh.` would resolve there; the behaviour
differs by platform. `path_identity` (`claude_cfg/path_identity.py:27-30`) strips trailing
dots for comparisons, but it is applied after the `is_file()` check, not before.

Test coverage: every reference test puts a space after the path, such as
`tests/test_reference_allow_list.py:44` (`"See ~/.claude/{state_file} for details."`) and
`:53` (`~/.claude/latest.md and ~/.claude/notes/latest for details.`). `grep` over
`tests/test_reference_rules.py`, `test_reference_allow_list.py` and
`test_source_references.py` for a path directly followed by `.`, `,` or `)` finds none.

## Why it matters

References are how hook and status-line scripts travel with the config
(`claude_cfg/file_references.py:4-7`). Prose in `CLAUDE.md` is a natural place for a
sentence-final path. The failure is silent, on save, and shows up only when the script is
missing after a restore on another machine.

## Scope to decide

- Trim trailing `.`, `,`, `;`, `:` and similar from the capture before resolving it.
- OR try the capture as written and then again without its trailing punctuation.
- OR change the character class so a path cannot end in a dot, and accept that a real name ending in `.` is not supported.
- Add tests for a path at the end of a sentence, in quotes and in parentheses.

No code change made by this ticket. It is an observation on the record.
