# `status` ends with "Nothing to do." when the backend could not be checked, including when its library is not installed

Status: OPEN · Priority: LOW · Type: wrong message, a test asserts it · Cost: none

> Reported 2026-11-29 by an implementer as: `status` says "Nothing to do." when a
> backend library is missing. Evidence below was gathered by reading the code at
> commit `842dbdb`. Related by area: `some-plugin-hints-still-name-commands-the-user-cannot-type.md`.
> The session-start notice already handles the missing library (see Evidence); `status` does not.

## Symptom

With a sync backend whose library is not installed (for example `r2` or `s3` without `boto3`,
the normal case for a user who set the backend up with `claude-cfg init` and then uses the
plugin), `status` prints a yellow "Remote: could not check (...)" line and then a bold closing
line "Nothing to do.". The closing line says the opposite of the line above it. The same happens
for any other remote failure with no local change, such as an unreachable backend.

## Evidence

The closing text, `claude_cfg/cli/status_output.py:36`:

```
        SuggestedAction.NONE: "Nothing to do.",
```

How a failed check becomes NONE, `claude_cfg/sync_status.py`:

```
108-113  def check_remote(...): ... except Exception as error: return RemoteStatus(checked=True, error=str(error) or type(error).__name__)
123-133  def suggest_action(...):
             local_changed = ...
             if remote.is_newer: ...
             if local_changed: return SuggestedAction.PUSH
             if state is None and remote.checked and remote.error is None and remote.latest is None: ...
             return SuggestedAction.NONE
```

`remote.error` set and no local change falls through to `NONE`. The provider is built inside the
remote check (`claude_cfg/core.py:290-291`), so `BackendLibraryMissingError` raised by
`claude_cfg/backend_library.py` is reported as the error text, then ignored by `suggest_action`.

The line above it, `claude_cfg/cli/status_output.py:115`:

```
        console.print(f"[yellow]Remote: could not check ({shown(remote.error)})[/yellow]")
```

So the output is both lines together. The session-start path does it differently:
`claude_cfg/cli/session_hook_commands.py:35-42` asks `missing_backend_library(cfg)` and
sets `save_unavailable` so "the notice never suggests a save that would fail". `status_command`
(`claude_cfg/cli/status_command.py:33-57`) does not call `missing_backend_library` at all.

A test asserts the current behaviour, `tests/test_sync_status.py:127-132`:

```
def test_status_reports_a_provider_that_cannot_be_built(provider):
    def broken_factory():
        raise ImportError("boto3 is not installed")

    status = core.status(CFG, provider_factory=broken_factory)
    assert status.remote.error == "boto3 is not installed"
    assert status.suggested_action is SuggestedAction.NONE
```

`tests/test_backend_library.py` covers `save` and `session-hook start` with a hidden library
(`plugin_name`, `hide_library`) but not `status`.

## Why it matters

A user who runs `/config-history:history` or `status` sees "Nothing to do." while saving is
impossible and auto-save is failing. The warning is there but contradicted by the line meant to
tell them what to do next. Local changes still produce "save" advice, which is also wrong for the
same user since the save would fail.

## Scope to decide

- Add a `SuggestedAction` (or a plain closing line) for "the backend could not be checked", with the pip hint for a missing library, as the session-start notice has.
- OR reuse `missing_backend_library` and `save_unavailable_text` in `status` the way the hook does.
- Change the assertion at `tests/test_sync_status.py:132` with the fix; it pins the current text on purpose or by accident, which is worth deciding.

No code change made by this ticket. It is an observation on the record.
