# If `CLAUDE_CFG_HOME` points inside a tracked part of `~/.claude`, the key file and the computer id would be captured into saved versions

Status: OPEN · Priority: LOW · Type: missing safeguard against a misconfiguration, reasoned from the code · Cost: none

> Found 2026-11-29 by the independent review of the history folder feature
> (reviewer: Fable 5.2, read-only, scratch folders only). Not fixed in 0.3.0.
> Lines below are as of commit `842dbdb`; fixes for other findings are being
> written now and will move them. Reasoned from the code, not reproduced. It needs
> the user to set the variable to such a place, so it is a user misconfiguration.
> Related by area: `drive-less-tool-home-on-windows-accepted-by-the-plugin-and-refused-by-the-tool.md`
> (another case of a tool home the code accepts without question).

## Symptom

Nothing stops `CLAUDE_CFG_HOME` from naming a folder inside a part of `~/.claude` that
a save captures, such as `~/.claude/skills/cfg`. The tool's own files then sit in a
captured folder: `history-folder.key`, `computer-id`, `config.json`, `state.json`,
backups and the default history. Nothing excludes the key file by name, so a save
puts the key into the version, and from there into a synced folder.

## Evidence

Reasoned from the code, not reproduced.

How the tool home is resolved, `claude_cfg/paths.py:73-91`:

```
CLAUDE_CFG_HOME_ENV = "CLAUDE_CFG_HOME"
def _configured_tool_dir():   # the folder CLAUDE_CFG_HOME names, when it is an absolute path
    raw = os.environ.get(CLAUDE_CFG_HOME_ENV, "").strip()
    ...
    return candidate if candidate.is_absolute() else None
def config_dir():
    return _configured_tool_dir() or _home() / ".claude-cfg"
```

The only test is that the path is absolute. `claude_dir()` (`claude_cfg/paths.py:58-60`) is
not consulted. The key file and the computer id are
`config_dir() / "history-folder.key"` (`claude_cfg/paths.py:121-123`) and
`config_dir() / "computer-id"` (`claude_cfg/paths.py:116-118`); the id file is named
`computer-id`, not `computer.id`.

What is captured: the tracked list defaults to `settings.json`, `CLAUDE.md`, `commands/`,
`skills/`, `agents/`, `plugins/`, `keybindings.json`, `themes/`, `rules/`, `output-styles/`,
`workflows/` (`claude_cfg/config.py:9-21`). A tool home under any folder in that list
(`plugins/` is cut down to two files by the allowlist) is inside a tracked root.

What the exclusion filter holds back, `claude_cfg/exclusion_filter.py:36-39`: names
`.credentials.json`, `.ds_store`, `thumbs.db`, `.claude.json`; the prefix `.claude.json.backup`;
`.log` files; the top folders `projects`, `todos`, `statsig`, `shell-snapshots`, `ide`, `logs`
and `_external`. `history-folder.key` and `computer-id` are in none of them
(`grep -n "history-folder\|computer-id\|config_dir" claude_cfg/exclusion_filter.py claude_cfg/tracked_files.py`
finds nothing).

The checks that do exist run the other way. `resolve_chosen_folder`
(`claude_cfg/history_folder.py:97-113`) refuses a chosen history folder that is inside the
Claude folder or the tool folder, or that contains the tool folder, so that "its key file
and settings must never be synced". The key-file check in `folder use` is the same
idea (`claude_cfg/history_key_setup.py:110-117`). None of them relates the tool home to
the Claude folder.

Decision row 24 (`docs/DECISIONS.md:33`) says the key is "never written to the chosen
folder". A capture of the key into a version, with the history in a chosen folder, would
write it there.

## Why it matters

Low. It takes an unusual setting, and the default home (`~/.claude-cfg`) is outside the
Claude folder. If it happens, the default local history under the tool home would also
be captured into each version, so versions would grow with every save. For an
unencrypted history the key would sit in the version in plain form; for an encrypted
one it would sit inside the data it opens, which is no help to anyone who has the
history and no use for recovery either (reasoned, not checked).

## Scope to decide

- Always exclude `history-folder.key` and `computer-id` from capture by name, in
  `claude_cfg/exclusion_filter.py`, wherever they appear.
- OR refuse a tool home inside the Claude folder, with a message, when the tool starts
  (the variable is read in `claude_cfg/paths.py`).
- OR both: the name filter covers the files, the refusal covers the whole folder.
- OR leave as is, with a line in the README next to `CLAUDE_CFG_HOME`
  (`README.md:337`) saying not to point it inside `~/.claude`.

No code change made by this ticket. It is an observation on the record.
