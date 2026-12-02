# An empty or non-object config.json makes `folder show` and `folder use-default` die with a bare Python error, so setup cannot repair a damaged config

Status: OPEN · Priority: MEDIUM · Type: defect, error handling · Cost: none

> Found 2026-12-02 by the independent review of the row 34 implementation,
> reproduced by the fix round of decision row 35 (Opus 5.5, temp HOME). Not
> fixed in that round. Differs from the tracked-list ticket
> (`config-set-tracked-stores-a-json-list-as-a-string-and-the-next-save-dies-with-a-typeerror.md`):
> there the file is valid JSON with one wrong value.

## Symptom

When `~/.claude-cfg/config.json` exists but is empty, or holds valid JSON that
is not an object (such as `[]`), `folder show` and `folder use-default` print
one line with a Python exception name and exit 1. The setup skill starts with
`config-history folder show --json`, so `/config-history:setup` stops at step 1
and cannot repair the config. Since decision row 34 a config file counts as
"set up" whatever it says (`claude_cfg/setup_gate.py`, `is_set_up`), so the
commands go the set-up path and fail while reading it. The same output at
HEAD (`30c9e06`) and in the working tree of the row 35 fix round.

## Evidence

```
$ printf '' > ~/.claude-cfg/config.json        # temp HOME
$ claude-cfg folder show
JSONDecodeError: Expecting value: line 1 column 1 (char 0)
[exit 1]
$ claude-cfg folder use-default
JSONDecodeError: Expecting value: line 1 column 1 (char 0)
[exit 1]

$ printf '[]' > ~/.claude-cfg/config.json
$ claude-cfg folder show
AttributeError: 'list' object has no attribute 'get'
[exit 1]
$ claude-cfg folder use-default
AttributeError: 'list' object has no attribute 'get'
[exit 1]
```

Same four results with the package from `git archive HEAD claude_cfg`.

## Why it matters

A config cut short by a full disk, or edited by hand, leaves the user with no
way back through the plugin: every command says only an exception name, and
the setup skill shows that output and stops. The fix today is to delete the
file by hand, which the user is never told. Nothing is lost: the history
folder and its versions are untouched.

## Scope to decide

- A config that cannot be read as a JSON object raises one `ClaudeCfgError`
  that names the file and says what to do (such as move it aside and run setup
  again), from `config.load`.
- OR `folder use-default` and `folder use` treat an unreadable config as "not
  set up" and keep a copy of it before writing a new one
  (`claude_cfg/config_backup.py`), so setup repairs it.
- Either way, `folder show --json` should report something the setup skill can
  act on rather than fail.

No code change made by this ticket. It is an observation on the record.
