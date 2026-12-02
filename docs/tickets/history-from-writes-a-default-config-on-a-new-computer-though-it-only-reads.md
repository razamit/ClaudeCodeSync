# `history --from PATH` creates `~/.claude-cfg/config.json` on a brand new computer, although it is a read-only command

Status: CLOSED (2026-12-02), fixed by the change for decision row 34, not committed yet when this was written · Priority: LOW · Type: side effect of a reading command · Cost: none

> Closed 2026-12-02: the first option under Scope to decide was taken, as part
> of decision row 34 (nothing is saved until the user has set the tool up).
> `load_or_create_config` is gone; no command and no hook writes a config any
> more except `init`, `folder use` and `folder use-default`. `history`, `diff`
> and `restore` with `--from` read with the default config held in memory
> (`config_for_reading` in `claude_cfg/cli/other_history_options.py`), and
> without `--from` they refuse before setup and write nothing. Tests:
> `tests/test_not_set_up.py::test_reading_another_history_works_before_setup`
> and `::test_restore_from_a_folder_dry_run_works_and_writes_nothing` assert that
> neither `config.json` nor `history/` exists afterwards; the setup skill's own
> `history --from`, preview and restore checks in
> `tests/test_setup_skill_commands.py` assert no config on the new computer.

> Found 2026-11-29 by the independent review of the history folder feature
> (reviewer: Fable 5.2, read-only, scratch folders only), who called it harmless.
> Not fixed in 0.3.0. Lines below are as of commit `842dbdb`; fixes for other
> findings are being written now and will move them.

## Symptom

On a computer with no `~/.claude-cfg` yet (a new computer set up from another
computer's history), `config-history history --from PATH` writes
`~/.claude-cfg/config.json` and creates `~/.claude-cfg/history/`. The option's own
help says the history read with `--from` "is never written to" (the other history; this
computer's own folder is written), and the command prints "(never written to)" after
it, which a user can take for "nothing is written".

## Evidence

REPRODUCED by the reviewer, not re-run here: after `history --from PATH` on a new
computer, `~/.claude-cfg/config.json` existed. The reviewer's judgement was "harmless".

Where the write happens, from the command down:

```
claude_cfg/cli/app.py:62                      app.command("history", help=HISTORY_HELP)(list_command)
claude_cfg/cli/snapshot_commands.py:73        cfg = load_config_or_exit()
claude_cfg/cli/command_context.py:23          return load_or_create_config()
claude_cfg/default_history.py:49-55           try: return cfg_mod.load()
                                              except FileNotFoundError: pass
                                              default_config = build_default_config()
                                              cfg_mod.save(default_config)
claude_cfg/config.py:170-173                  def save(cfg): make_private_dirs(config_dir()); write_private_bytes(config_file(), ...)
claude_cfg/default_history.py:60-64           make_private_dirs(history_dir()); os.chmod(history_dir(), PRIVATE_DIR_MODE)
```

The file is `config_dir() / "config.json"` (`claude_cfg/paths.py:94-95`, with the folder from `:85-91`), which
is `CLAUDE_CFG_HOME` or `~/.claude-cfg`. The `--from` branch comes after this
call, `claude_cfg/cli/snapshot_commands.py:75`. The same call comes first in the other
reading commands, `restore` and `diff` (`claude_cfg/cli/restore_commands.py:135` and
`:161`), and in `history` and `list` without `--from`.

It is deliberate for commands that save: the docstring of `load_config_or_exit`
(`claude_cfg/cli/command_context.py:19-21`) says "With none yet, the automatic
local-history config, written now, so commands work before any setup". No decision row
in `docs/DECISIONS.md` mentions it (`grep -n -i "load_or_create\|before any setup\|written now"`
finds nothing). A read-without-write version already exists next to this one,
`claude_cfg/cli/folder_commands.py:49-54` (`_saved_or_default_config`: "The saved
config, or the automatic default without writing it").

Beyond what the reviewer saw, the code also creates the `history/` folder under the tool
folder, `claude_cfg/default_history.py:60-64`, which the reviewer's report does not
mention.

## Why it matters

Low. The file is the same one the first save would write, owner-only, and the folder
holds no versions. What it changes: a computer that only looks at another history
has a config and an empty default history folder afterwards, and `is_automatic_default`
(`claude_cfg/default_history.py:39`, the `AUTOMATIC_DEFAULT_KEY` flag) is already set
when the first real command runs. Nothing is lost and nothing leaves the computer.

## Scope to decide

- Do not write a config from a reading command: use the `_saved_or_default_config`
  pattern in `history`, `list`, `diff` and `restore --dry-run`, and write only when a
  command saves or switches.
- OR leave as is, and change the word "never written to" in the `--from` help and the
  reading line so it says it is about the other history.

No code change made by this ticket. It is an observation on the record.
