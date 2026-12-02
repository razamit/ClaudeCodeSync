# `restore --from PATH --key-file FILE` accepts a key file that sits inside the synced folder with no warning, while `folder use --key-file` refuses it

Status: OPEN · Priority: LOW · Type: inconsistent check, missing warning · Cost: none

> Found 2026-11-29 by the independent review of the history folder feature
> (reviewer: Fable 5.2, read-only, scratch folders only). Not fixed in 0.3.0.
> Lines below are as of commit `842dbdb`; fixes for other findings are being
> written now and will move them. Same rule as decision row 24 in
> `docs/DECISIONS.md`; no other ticket covers it.

## Symptom

`folder use --key-file FILE` refuses a key file that lies inside the chosen folder.
`restore --from PATH --key-file FILE` (also `history --from` and `diff --from`) takes the
same kind of file with no check and no warning. A user who keeps the key next to the
history it protects, and reads that history from a second computer, gets no sign that
this defeats the encryption.

## Evidence

REPRODUCED by a reviewer, not re-run here: `restore --from PATH --key-file FILE` with
`FILE` inside `PATH`'s synced folder was accepted without a warning.

Decision row 24 (`docs/DECISIONS.md:33`), the relevant words: "The key is random, made by
the tool, kept in a file on the computer only, never shown in the conversation and never
written to the chosen folder." and "a synced folder is readable by the provider and by
anyone who gets into the account."

The check on the `folder use` path, `claude_cfg/history_key_setup.py:103` calls
`_refuse_key_inside`, defined at `:110-117`:

```
def _refuse_key_inside(key_file: Path, chosen_folder: Optional[Path]) -> None:
    if chosen_folder is not None and is_same_or_inside(key_file.resolve(), chosen_folder):
        raise KeyFileError(
            f"The key file {key_file} is inside the history folder, where it would be synced "
            "next to the versions it protects. ..."
        )
```

The `--from` path, `claude_cfg/other_history.py:60-73` (`OtherHistory.from_options`), resolves
the history folder (`resolve_existing_folder(raw_from)`, line 62) and the key file
(`expand_home(raw_key_file)`, line 69), checks only that the key file path is absolute (lines
70-71), and calls `read_key(key_file)` (line 72). It never compares the two paths. The option
parsing that hands them in is `claude_cfg/cli/other_history_options.py:21-32`, which has no
such check either. `is_same_or_inside` is imported only in `claude_cfg/history_key_setup.py:16`
and `claude_cfg/history_folder.py`; `other_history.py` does not use it.

`SECURITY.md:71` states the `folder use` side ("A key file given with `--key-file` (a copy
from another computer) is refused when it lies inside the chosen folder") and nothing about
`--from`.

## Why it matters

Low. `--from` never writes, and the key is read once and not kept
(`other_history.py:72`, comment "the key is not kept"). It is a missing warning, not a leak
made by the command: the key was already in the synced folder before `--from` ran. But the
user may carry on to `folder use` with the same file and be refused there, and a user who
is told nothing here learns that their key is exposed only at that point, or never.

## Scope to decide

- Warn in one line when the key file lies inside the folder given with `--from`, and go on.
- OR refuse, as `folder use` does.
- OR leave as is, since the user may have nowhere else to carry the key from when reading
  another computer's history, and refusing would block the one way to recover it.

No code change made by this ticket. It is an observation on the record.
