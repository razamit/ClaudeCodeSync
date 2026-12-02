# Three functions in `claude_cfg/core.py` (`build_snapshot_store`, `push`, `prepare_pull`) are at or over the owner's limit of 30 to 40 lines per function

Status: OPEN · Priority: LOW · Type: code size, owner's rule · Cost: none

> Noticed on 2026-11-29 during the fixes that followed the independent review of
> the setup feature, reported by an implementer and checked against the code here.
> Not fixed in 0.3.0. Counted at commit `b58ba24`, lines relative to the repository root. The rule
> is in the owner's global `CLAUDE.md` ("Max 30-40 lines per function"). Same kind as
> `readme-is-580-lines-over-the-500-line-file-limit.md` (a file over its limit).

## Symptom

Three functions in `claude_cfg/core.py` are 38 to 41 lines from the `def` line to their last
line. Counted without the docstring and blank lines they are 27, 35 and 30. Which count the
owner's rule means is not stated, so the table gives both.

## Evidence

Counted with Python's `ast` module on the file as of `b58ba24`, with `end_lineno - lineno + 1` for the
total, and the docstring and blank lines taken out for the second number. Not counted by hand.

| Function | Lines in the file | `def` to last line | Without docstring and blank lines |
| --- | --- | --- | --- |
| `build_snapshot_store` | `claude_cfg/core.py:60-99` | 40 | 27 |
| `push` | `claude_cfg/core.py:113-150` | 38 | 35 |
| `prepare_pull` | `claude_cfg/core.py:153-193` | 41 | 30 |

`build_snapshot_store` is a 10-line signature, a 12-line docstring, one blank line and 17 lines of
body. The next longest function in the file, `prepare_pull_from_other`
(`claude_cfg/core.py:196-224`), is 29 lines by the first count and 24 by the second. The file itself
is 322 lines, under the 500-line limit.

## Why it matters

Nothing is broken. The rule is the owner's. Counted `def` to last line, `prepare_pull` (41) is over 40,
`build_snapshot_store` (40) is at it and `push` (38) is just under. Counted without docstring and blank
lines, all three are inside or under the 30 to 40 band (35, 30 and 27). `core.py` is
the file that wires the pieces together, so it is where new options tend to be added.

## Scope to decide

- Split each into smaller functions, for example move the passphrase wiring out of `build_snapshot_store` into a helper, and the plan and apply parts out of `push` and `prepare_pull`.
- OR decide that signatures and docstrings do not count toward the limit, and note it in the project `CLAUDE.md`, which closes the ticket without code changes.
- OR leave them until the next time `core.py` is edited for a feature.

No code change made by this ticket. It is an observation on the record.
