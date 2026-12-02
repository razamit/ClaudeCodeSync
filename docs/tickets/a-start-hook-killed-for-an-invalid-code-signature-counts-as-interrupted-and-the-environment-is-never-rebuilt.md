# The plugin counts SIGKILL as "interrupted", so an environment that macOS kills every time for an invalid code signature is never rebuilt and the user is never told

Status: OPEN · Priority: LOW · Type: gap in failure detection, reasoned from the code · Cost: none

> Noticed on 2026-11-29 during the fixes that followed the independent review of
> the setup feature, reported by an implementer and checked against the code here.
> The macOS behaviour (SIGKILL for an invalid code signature) is as reported and as the
> code comment states it; it was not reproduced. Not fixed in 0.3.0. Lines are as of commit
> `b58ba24`. The "interrupted" rule came from commit `8a60a38` ("a start hook killed by a
> signal is not a broken environment").

## Symptom

When the tool's session hook exits with a kill signal, the plugin does not rebuild its Python
environment and says nothing to the user. That is right for a kill from outside (the computer
slept, the shell closed). It is wrong when the environment itself is what gets killed on every run:
macOS ends a program with an invalid code signature with SIGKILL. The exit code is the same, so the
plugin cannot tell the two apart, and an environment broken in that way stays broken, with a line
in the log file and no history saved.

## Evidence

The signals that count, and the comment that already names this case,
`scripts/config_history_process.py:23-31`:

```
# ... SIGKILL (killed, as when the computer slept or
# the shell was closed) ... (macOS also sends SIGKILL to a program whose code
# signature is invalid; that exit code looks the same as a kill from outside,
# so it is still taken as interrupted.)
INTERRUPTING_SIGNALS = frozenset({1, 2, 9, 15})
```

`was_interrupted` returns true for a negative return code whose signal is in that set
(`scripts/config_history_process.py:39-49`). A start hook that was interrupted is not broken:
`environment_is_broken` returns `not result.succeeded and not result.interrupted`
(`scripts/config_history_hook.py:205-216`). In `_start_current_environment` the broken branch
schedules a rebuild, and the interrupted branch only writes to the log
(`scripts/config_history_hook.py:125-127`):

```
elif result.interrupted:
    self._log("session-hook start was interrupted (exit code {}), not rebuilding".format(
        result.returncode))
```

Nothing is emitted for the user in that branch. The first save after a build treats a signal the
same way and records nothing (`scripts/config_history_installer.py:196-197`). The tests pin the
behaviour for -9 and -15 (`tests/test_installer_back_off.py:108-114` for the start hook, `:117-127` for the first save).

## Why it matters

The case needs an environment whose binary macOS refuses by signature, on every session start. The
user would see no saved versions and no notice, and the only trace is the plugin's log. A kill from
outside is far more common, which is why the code takes the other side. Priority is LOW because the
signature case is a possibility the implementer named, not one seen in a real session.

## Scope to decide

- Count repeated interruptions in a row as broken: keep a counter in the plugin's data folder (the install status file is `install-status.json`, `scripts/config_history_state.py:59-60`) that grows on each interrupted start and resets on a success, and treat it as a failed environment after a set number (three, say).
- OR accept it, and keep the comment at `scripts/config_history_process.py:28-30` as the record.

No code change made by this ticket. It is an observation on the record.
