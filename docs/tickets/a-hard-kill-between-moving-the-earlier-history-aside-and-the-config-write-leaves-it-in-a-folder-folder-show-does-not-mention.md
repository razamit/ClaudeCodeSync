# A hard kill between moving the earlier history aside and the config write leaves it in a folder `folder show` does not mention

Status: OPEN · Priority: LOW · Type: lost track of data · Cost: small

> Filed under decision row 38, which names it as not fixed. Differs from
> `a-crash-between-the-config-write-and-the-new-computer-id-leaves-saving-refused-and-an-orphan-subfolder.md`,
> which is about the computer id after the config write; this one is before it.

## Symptom

A setup from nothing (`folder use-default` or `folder use <path>`) renames
`~/.claude-cfg/history` to `~/.claude-cfg/history-earlier-<date>-<time>`
first (`claude_cfg/earlier_history_move.py`), and puts it back when the setup
fails with an exception. A hard kill after the rename and before the config
is written (power loss, `kill -9`, the terminal closed while the process is
stuck) runs no put-back. The computer is then left with no `config.json`, no
`state.json`, an empty `~/.claude-cfg/history` (for `use-default`) and the
earlier versions in the `history-earlier-*` folder. `folder show` counts only
`~/.claude-cfg/history`, so it says nothing about them, and the setup skill
does not offer them. The next setup does not move anything either, since the
tool's own history folder is then empty.

## Evidence

Reproduced on 2026-12-02 in a temp HOME, with `claude_cfg.config.save`
replaced by `os._exit(9)` for one run:

```
$ claude-cfg folder use-default      # first setup, then `save second`, then rm config.json
$ claude-cfg folder use-default      # killed with os._exit at the config write
(exit 9)
$ ls ~/.claude-cfg
autosave.lock history history-earlier-20261202-132410 machine-fingerprint
$ ls ~/.claude-cfg/history ~/.claude-cfg/history-earlier-*/snapshots
~/.claude-cfg/history:
~/.claude-cfg/history-earlier-20261202-132410/snapshots:
001_20261202T112410_auto-first-version_248855.zip
002_20261202T112410_second_6fce60.zip
$ claude-cfg folder show
claude-cfg is not set up yet, so nothing is saved.
To set it up, run `claude-cfg folder use-default` to save it in this tool's own folder, ...
```

## Why it matters

Nothing is lost: the versions are whole, and `history --from` and `restore
--from` read them, and `folder scan ~/.claude-cfg` lists the folder. But the
user is no longer told they exist, so a plugin user who relies on the setup
skill may never find them. It needs a hard kill inside a window of a few
milliseconds during a setup from nothing, which is itself rare.

## Scope to decide

- Have `folder show` before setup also count the `history-earlier-*` folders
  beside the tool's own history folder, and the skill mention them.
- OR write a small marker before the rename and remove it after the config
  write, so the next command can put the folder back.
- OR leave it, since the data is safe and reachable with `--from`.

No code change made by this ticket. It is an observation on the record.
