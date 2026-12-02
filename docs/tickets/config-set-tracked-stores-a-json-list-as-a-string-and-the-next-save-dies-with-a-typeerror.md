# `config set tracked '[...]'` stores a JSON list as a string, and the next save dies with a TypeError

Status: OPEN · Priority: LOW · Type: defect, input validation · Cost: none

> Found 2026-12-02 by the independent review of the row 34 implementation,
> reproduced by the fix round of decision row 35 (Opus 5.5, temp HOME). Not
> fixed in that round. Differs from
> `an-empty-or-non-object-config-file-makes-folder-show-and-setup-die-with-a-bare-python-error.md`:
> here the file is a valid object with one value of the wrong type.

## Symptom

`claude-cfg config set KEY VALUE` (`claude_cfg/cli/config_commands.py`,
`config_set`) stores VALUE as text. For `tracked`, which must be a list, it
accepts `'["settings.json"]'`, says "Set tracked = [...]" and writes the
string. The next `save`, and every automatic save, then fails with a bare
`TypeError`. Same at HEAD (`30c9e06`) and in the working tree of the row 35
fix round.

## Evidence

```
$ claude-cfg folder use-default                       # temp HOME
$ claude-cfg config set tracked '["settings.json"]'
Set tracked = ["settings.json"]
[exit 0]
$ grep '"tracked"' ~/.claude-cfg/config.json
  "tracked": "[\"settings.json\"]",
$ claude-cfg save one
TypeError: can only concatenate str (not "list") to str
[exit 1]
```

Same output with the package from `git archive HEAD claude_cfg`. After a
change to `settings.json`, session start says:

```
$ claude-cfg session-hook start
{"systemMessage": "claude-cfg: auto-save failed (can only concatenate str (not \"list\") to str)."}
```

## Why it matters

The command says the change worked, and then every save fails. Automatic saves
fail quietly at session end, and session start shows the line above, which
does not point at the config. The history
stops growing until the user finds the cause. Only someone who edits the
tracked list from a terminal can reach it; the plugin skills never run
`config set`.

## Scope to decide

- `config set tracked` parses its value as a JSON list of strings, or refuses
  anything else with a message, before writing.
- OR `config set` refuses `tracked` and a separate command edits the list.
- Either way, a config whose `tracked` is not a list of strings could be
  refused at load with one message that names the key, so a hand edit gets
  the same answer.

No code change made by this ticket. It is an observation on the record.
