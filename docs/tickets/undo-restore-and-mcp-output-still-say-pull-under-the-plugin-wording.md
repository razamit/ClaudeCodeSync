# Several undo, restore and MCP messages still say "pull" where the plugin and the local history say "restore"

Status: OPEN · Priority: LOW · Type: wording gap · Cost: none

> Reported 2026-11-29 by an implementer as: several plugin-facing undo and MCP output
> lines still say "pull". Evidence below was gathered by grep and reading at commit
> `842dbdb`. Related, and different: `some-plugin-hints-still-name-commands-the-user-cannot-type.md`
> is about commands the user cannot type; this one is about the word for the action.

## Symptom

The tool picks its words once, in `claude_cfg/command_wording.py`: `restore_verb` is
`"restore"` for the plugin and the automatic local history, `"pull"` for a backend set up with
`claude-cfg init` (`command_wording.py:50-52`). Some messages do not go through it and have
"pull" written in. A plugin user reads, for instance, "The last pull restored into ..." after
only ever using `/config-history:restore` and `/config-history:undo`.

## Evidence

User-visible strings with "pull" fixed in the text, none routed through `CommandWording`
(path:line, then the text):

```
claude_cfg/undo_manager.py:140       "The files of the last pull were already put back; only its MCP server "
claude_cfg/undo_manager.py:170       "This pull also changed MCP servers, and they cannot be put back here: "
claude_cfg/undo_manager.py:180-181   "The last pull restored into {manifest.target_dir}, but this command would undo it in {current}. Set CLAUDE_CONFIG_DIR to match the pull and run undo again."
claude_cfg/undo_manager.py:232       "what the pull changed, so it cannot be undone automatically."   (only for a 0.2 backup, so sync-era by definition; lowest priority)
claude_cfg/cli/restore_output.py:125 "changed after the pull (--force)."          (the full line: "Replaced N file(s) that had changed after the pull (--force).")
claude_cfg/cli/restore_output.py:130 "The sync state was left as it is, because a later push or pull "
claude_cfg/cli/restore_output.py:67  "File and folder swapped (pull stops)"
claude_cfg/cli/mcp_output.py:13      ONLY_LOCAL_NOTE = "a normal pull keeps these; `pull --exact` would remove them"
claude_cfg/mcp_cli_preflight.py:76   "... Update Claude Code and pull again"
claude_cfg/restore_writer.py:84      "this machine and the snapshot. Move these aside and pull again: "
claude_cfg/cli/restore_commands.py:109  f"pull --exact would delete {what} and there is no "
claude_cfg/cli/restore_commands.py:113  "Pull cancelled. Nothing was changed."
claude_cfg/cli/mcp_prompts.py:29     "MCP server sync is on. User-scope servers travel with each push; a pull "
```

Help text, shown by `--help` (CLI, lower priority):

```
claude_cfg/cli/restore_commands.py:131   """Pull a snapshot and restore it to ~/.claude/."""
claude_cfg/cli/restore_commands.py:171   "Revert even files that changed after the pull."
claude_cfg/cli/restore_commands.py:182-183  "When the most recent pull was already undone, revert the newest earlier pull that was not."
```

Already worded through `CommandWording`, for comparison: `undo_manager.py:111`
(`f"These files changed after the {self._wording.restore_verb}, ..."`), `undo_selection.py:45-70`,
`cli/output.py:155` and `cli/restore_output.py:139-142`.

Found but not user-visible, so not a defect: `claude_cfg/backup_manager.py:39`
`NOTHING_TO_UNDO_MESSAGE = "There is no pull to undo."` is replaced by
`undo_selection.py:45` (`f"There is no {self._wording.restore_verb} to undo."`) for every caller; its only
other users are `backup_manager.py:214` and `:222`, both reached through that selector.
`claude_cfg/snapshot_store.py:210` names `pull --key` through `shell_command_hint` and is reached only on a
shared sync backend.

Test coverage: `grep -rn "pull --exact would\|Pull cancelled\|a normal pull keeps\|pull again\|pull stops\|already moved it" tests`
finds nothing, so no test pins these strings and none checks that the plugin wording is free of "pull".
The tests that assert "pull" (`tests/test_local_wording.py:92-95`) are for a sync backend on purpose.

## Why it matters

A person who only knows `restore` and `undo` meets a word for an action they never named, in the
messages that appear when something goes wrong (an undo that is refused, an MCP restore that is
skipped). It is wording only; nothing breaks. It also weakens the claim in `command_wording.py:1-9`
that output code asks the wording object instead of deciding itself.

## Scope to decide

- Route each line above through `CommandWording.restore_verb` (and `save_verb` for the push half of line 130), with the sync words kept for a backend set up with `init`.
- Split the list: fix the plugin-reachable ones (`undo_manager.py:140,170,180-181`, `restore_output.py:67,125,130`, `mcp_output.py:13`, `mcp_cli_preflight.py:76`, `restore_writer.py:84`) and leave `mcp_prompts.py:29` and the `--help` text, which are CLI only.
- Add one test that runs the plugin wording over these paths and asserts "pull" does not appear.

No code change made by this ticket. It is an observation on the record.
