# Reference expansion drops only the top-level `permissions` key of `settings.json`, so a path fenced off elsewhere in the settings, such as `sandbox.filesystem.denyRead`, is still followed

Status: OPEN · Priority: LOW · Type: gap in a rule, mechanics reproduced by the reviewer, Claude Code's schema not checked · Cost: none

> Noticed on 2026-11-29 by the independent review of commit `8a60a38` (reviewer: Fable 5.2,
> read-only), and checked against the code here. The reviewer reproduced the mechanics. Neither the
> reviewer nor this ticket checked Claude Code's current settings schema for the key
> `sandbox.filesystem.denyRead`, so whether that key exists in that form is not established. Not
> fixed in 0.3.0. Lines are as of commit `b58ba24`. The rule it extends is decision rows 26 and 27 in
> `docs/DECISIONS.md`.

## Symptom

A reference is a path that a tracked file names, and a push adds the file it points to when it is a
script or a Markdown file. To stop a path that is being fenced off from being saved, the scan of
`settings.json` and `settings.local.json` leaves out the `permissions` section, which holds the allow,
deny and ask rules. It leaves out nothing else. A path fenced off in another section, such as a
`sandbox.filesystem.denyRead` list, is still read as a reference, so a Markdown file or a script named
there is saved into the version.

## Evidence

The rule, `claude_cfg/file_references.py:47-48` and `:245-268` (the key is dropped at line 267):

```
SETTINGS_FILE_NAMES = frozenset({"settings.json", "settings.local.json"})
PERMISSIONS_KEY = "permissions"
...
if isinstance(settings, dict):
    settings = {key: value for key, value in settings.items() if key != PERMISSIONS_KEY}
return json.dumps(settings, ensure_ascii=False)
```

The scan runs the reference pattern over that text (`claude_cfg/file_references.py:205-218`,
`_references_in`), so every other key is scanned, nested or not. A value such as
`"~/.claude/private-notes.md"` under `sandbox.filesystem.denyRead` matches, passes
`may_add_by_reference` (`.md` is allowed, and the name is not on the deny list), and is added by
`_addable_reference` (`claude_cfg/file_references.py:220-243`).

The module's own text says only `permissions` is covered: "Text inside the ``permissions`` section of a
Claude settings file is never a source of references" (`claude_cfg/file_references.py:11-13`).
The tests that exercise this rule use the `permissions` key (`tests/test_reference_rules.py:22-23`,
`tests/test_reference_allow_list.py:97`, `:120-122`). A search of `tests` and `claude_cfg` for `denyRead` and `sandbox`
finds nothing relevant, so no test puts a path under any other key.

Not run here: no CLI and no tests were run for this ticket. The reviewer's reproduction is the report
of the mechanics; it was not repeated.

## Why it matters

A user who lists a Markdown notes file in a deny list so Claude never reads it may not expect it to be copied into
every version and, with a chosen history folder, into a synced folder (encrypted only if they chose
encryption). Only a script or `.md` file is captured, so a secret `.env` or key file is not (the deny list
stops those, `claude_cfg/file_references.py:85-95`). The size of the problem depends on whether current
Claude Code settings really have such keys, which was not checked.

## Scope to decide

- Check Claude Code's current settings schema for every key that holds fenced-off paths, then drop those keys as well as `permissions`.
- OR scan only the keys that mean "run this" (`hooks`, `statusLine` and similar) instead of everything except `permissions`.
- OR accept it, and say in the README that a Markdown file or script named anywhere in `settings.json` outside `permissions` is saved.

No code change made by this ticket. It is an observation on the record.
