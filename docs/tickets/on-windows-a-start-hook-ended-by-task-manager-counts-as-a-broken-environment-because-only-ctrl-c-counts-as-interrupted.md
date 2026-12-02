# On Windows a start hook ended by Task Manager or a closed console may count as a broken environment, because only the Ctrl+C exit code counts as interrupted

Status: OPEN · Priority: LOW · Type: gap, read from the code and never run on Windows · Cost: none

> Noticed on 2026-12-01 while making the Windows CI jobs pass (`a0e6da5`,
> implementer Opus 5.5, tests only). Not a failing test: the product is
> unchanged and does what its code says. Related:
> `a-start-hook-killed-for-an-invalid-code-signature-counts-as-interrupted-and-the-environment-is-never-rebuilt.md`
> (the opposite error on macOS: a kill that should rebuild and does not) and
> `plugin-launcher-untested-on-windows-and-linux.md`. Progress entry of
> 2026-12-01 (Windows CI).

## Symptom

The plugin's start hook tells "stopped from outside" apart from "failed by
itself". A run stopped from outside is not a broken environment: no rebuild,
no failure count, no message. On POSIX that means a negative exit code for
SIGKILL, SIGTERM, SIGINT or SIGHUP. On Windows a child never returns a
negative code, and the code accepts exactly one value there:

`scripts/config_history_process.py:36-49` at `a0e6da5`:

```
WINDOWS_CONTROL_C_EXIT = 0xC000013A
...
    if windows:
        return returncode == WINDOWS_CONTROL_C_EXIT
    return returncode < 0 and -returncode in INTERRUPTING_SIGNALS
```

So on Windows only Ctrl+C (and the tool's own timeout code 124) counts as
interrupted. A process ended by Task Manager or `TerminateProcess` returns
whatever code the killer chose, commonly 1, which is the same as an ordinary
failure. The docstring of `was_interrupted` says "on Windows, Ctrl+C or a
closed console"; whether a closed console really gives `0xC000013A` was not
checked.

## Evidence

- Read from the code above. Nothing was run on Windows.
- CI run 46664079697 on `89d86f3` (windows-latest, Python 3.9 to 3.13): six
  tests in `tests/test_installer_back_off.py` failed because they fed the
  POSIX codes `-9`, `-15`, `-1`, `-2` and Windows correctly treated them as
  ordinary failures, for example
  `test_start_hook_killed_by_a_signal_is_not_a_broken_environment[-9] - assert '{"systemMess...stall.log"}\n' == ''`.
  `a0e6da5` fixed the tests by pinning the platform rules in fixtures
  (`posix_exit_codes`, `windows_exit_codes`) and added two Windows-rule tests:
  Ctrl+C is logged with no rebuild, and a negative code under the Windows
  rules still rebuilds.
- Looked up by the implementer: the Python `subprocess` docs say a negative
  return code means a signal "(POSIX only)"; CPython's
  `_winapi_GetExitCodeProcess` returns the code as an unsigned long, so
  `0xC000013A` arrives as 3221225786; Microsoft's NTSTATUS list names
  `STATUS_CONTROL_C_EXIT` as `0xC000013A`. Not looked up: the code after a
  closed console (possibly `0xC0000142`) and what Task Manager passes.

## Why it matters

A Windows user who ends a slow first session start from Task Manager, or
whose console closes during it, may get an environment rebuild and a failure
count for a run that did not fail. The cost is time and one message, not
data: a rebuild replaces the environment under the existing lock and
back-off. It is not known to happen; the plugin's start hook has never been
run on Windows at all.

## Scope to decide

- Run the start hook on a Windows machine, end it each way (Ctrl+C, closing
  the console, Task Manager), and record the exit codes. Then widen
  `was_interrupted` to the codes seen and correct the docstring.
- OR accept that only Ctrl+C is told apart on Windows, and make the docstring
  say exactly that.
