# `folder use-default --no-copy` does not check whether the default folder already holds encrypted versions, so nothing works out which key opens them

Status: CLOSED (2026-11-30), fixed on the integration branch in 8d676c0 (see the note below) · Priority: LOW · Type: gap, reasoned from the code · Cost: none

> Closed 2026-11-30: fixed on the integration branch in 8d676c0 (fix: close the
> second-round findings in the folder switch, --from reading and folder scan),
> test `tests/test_folder_switch_readers.py:202`
> (`test_going_back_without_copying_keeps_the_key_of_the_default_folders_versions`).
> Hash as of the integration branch, before the merge to
> `feat/hardening-and-coverage`.
> What the code does at 8d676c0: the first option under Scope to decide was
> taken. `FolderSwitchCopy.run` (`claude_cfg/folder_switch_copy.py:67-75`) skips
> the copy when `copy_versions` is false but still calls `_check_target_only`
> (`:90-106`), which opens the newest whole encrypted version in the target
> (`claude_cfg/target_version_check.py:36-54`, `TargetVersionCheck`) with each
> reading key and keeps the key that opens it in the config. With a new key
> that does not open it, the switch is refused before the config is written
> (`:104`; `tests/test_folder_switch_readers.py:184`). The lines quoted in the
> Evidence section (`history_folder_manager.py:197`, `:253-258`) are the old
> ones; the code moved. Not run by this session: the test was found and read,
> not executed.

> Noticed on 2026-11-29 during the fixes that followed the independent review of
> the setup feature, reported by an implementer and checked against the code here.
> Not reproduced: nothing was run. Not fixed in 0.3.0. Lines are as of commit
> `b58ba24`. Related, but a different case:
> `going-back-to-a-chosen-folder-after-use-default-no-copy-is-refused-for-good.md`
> (the same flag, but the failure there is a number clash on the next `folder use`).

## Symptom

Going back to the default folder normally runs a copy step that also works out which key
opens the encrypted versions the default folder already holds, and keeps that key in the
config. With `--no-copy` the copy step is skipped, so that work is skipped too. If the
default folder holds encrypted versions (left there by an earlier switch), the new config
says encryption is off and names no key that opens them.

## Evidence

Reasoned from the code, not reproduced.

With `--no-copy` the report is `None`
(`claude_cfg/history_folder_manager.py:197`):

```
report = self._copy_into(plan, prepared, create_missing=True) if copy_versions else None
```

The key that opened the existing versions is read from that report
(`claude_cfg/history_folder_manager.py:253-258`, `_reading_settings`):

```
if plan.choice.encrypts or report is None or report.reader_index is None:
    return None
```

so it returns `None`, and the config is built with no reading settings
(`claude_cfg/history_folder_manager.py:200`, `encryption_section(prepared, None)`), which gives
`{"enabled": False}` and nothing else (`claude_cfg/history_folder_config.py:37-40`).

The step that does the work when copying is `HistoryCopyManager._open_left_encrypted`
(`claude_cfg/history_copy.py:142-161`), reached only from `_count_existing` for a version
already in the target (`claude_cfg/history_copy.py:114-126`). The keys it tries come from
`reading_keys` (`claude_cfg/reading_keys.py:73-85`).

No test covers `--no-copy` with encrypted versions in the default folder:
the `--no-copy` tests (`tests/test_folder_unavailable.py:142-175`,
`tests/test_folder_switch_refusals.py:97`) do not put an encrypted version there.

## Why it matters

A user who encrypted the default history, moved to a chosen folder, and later goes back with
`--no-copy` (the way out of a missing folder) can end up with a default folder whose versions
the config does not know how to open. The versions are not lost and the key file is still on the
computer, but a restore or diff of such a version would fail until the key is named again. Rare:
it needs encrypted versions in the default folder, and the plugin offers `--no-copy` only when
the chosen folder is missing (`skills/setup/SKILL.md:68`).

## Scope to decide

- With `--no-copy` and no encryption chosen, still run the reading-key check against the target's existing versions (open one version per key, without copying anything).
- OR refuse `--no-copy` when the default folder holds encrypted versions, and say which command to use instead.
- OR accept it and say in the `--no-copy` output that encrypted versions already in the default folder may need `--key-file` to be read.

No code change made by this ticket. It is an observation on the record.
