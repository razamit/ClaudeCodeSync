# A test that calls `monkeypatch.undo()` also removes the fake home and the real-command guard, with no warning

Status: OPEN · Priority: LOW · Type: test isolation gap, read only · Cost: none

> Reported 2026-11-29 by an implementer as: calling `monkeypatch.undo()` inside a test
> removes the fake home that `tests/conftest.py` sets up, so the rest of that test reads
> the real `~/.claude-cfg`. Evidence below was gathered by reading `tests/conftest.py` and
> `claude_cfg/paths.py` at commit `842dbdb`. No test was written or run that does this, on purpose.
> Differs from the report in one respect: the same undo also removes the guard against running
> the real `claude` binary, so the exposure is wider than the home folder.

## Symptom

Three autouse fixtures in `tests/conftest.py` all patch through the one function-scoped
`monkeypatch` fixture. `monkeypatch.undo()` reverts everything that fixture has done, not just
what the test itself set. After a call in the middle of a test, the rest of that test runs with
the real home, the real environment variables and the real command runner.

## Evidence

The patches, all on the same `monkeypatch` object, `tests/conftest.py`:

```
22  monkeypatch.setattr(paths_mod, "_home", lambda: home)           (isolated_home, autouse)
23  monkeypatch.delenv(PASSPHRASE_ENV_VAR, raising=False)
24  monkeypatch.delenv(paths_mod.CLAUDE_CONFIG_DIR_ENV, raising=False)
25  monkeypatch.delenv(paths_mod.CLAUDE_CFG_HOME_ENV, raising=False)
26  monkeypatch.delenv(PROGRAM_NAME_ENV, raising=False)
27  monkeypatch.delenv(CLAUDE_CODE_SESSION_ENV, raising=False)
28  monkeypatch.delenv("CLAUDE_CFG_DEBUG", raising=False)
41  monkeypatch.setattr(typer.rich_utils, "FORCE_TERMINAL", False)   (plain_help_output, autouse)
56  monkeypatch.setattr(SubprocessCommandRunner, "run", refuse)      (no_real_commands, autouse)
```

Where the real folders come from once line 22 is undone, `claude_cfg/paths.py:34-37` and `:86-91`:

```
def _home() -> Path:
    if platform.system() == "Windows":
        return Path(os.environ.get("USERPROFILE") or Path.home())
    return Path.home()
...
    """This tool's own folder: ``CLAUDE_CFG_HOME`` or ``~/.claude-cfg``.
    return _configured_tool_dir() or _home() / ".claude-cfg"
```

So after `monkeypatch.undo()`, `claude_dir()`, the config file, the sync state and the history folder
all resolve under the real home, and `CLAUDE_CONFIG_DIR` and `CLAUDE_CFG_HOME` are back to whatever the
machine has set. A test that then saves, restores or runs `undo` writes into the owner's real
`~/.claude` and `~/.claude-cfg`. Undoing line 56 also lets `SubprocessCommandRunner.run` reach the real
`claude` binary again, which `no_real_commands` (`conftest.py:48-56`) exists to prevent.

The mistake is already known and avoided by hand. `tests/test_restore_mode_failures.py:85`:

```
    # A context, never monkeypatch.undo(): that would also undo the isolated home.
    with monkeypatch.context() as patch:
```

That comment is the only protection; no rule in `conftest.py`, `pyproject.toml`
(`[tool.pytest.ini_options]` holds only `testpaths`) or CI stops a new test from calling `undo()`.
`grep -rn "monkeypatch.undo" tests` finds only that comment; no test calls it today.

`conftest.py` also gives no check that the isolation is still in place at the end of a test.

## Why it matters

The failure is silent and lands on the owner's real configuration, the exact thing the fixture exists to
protect. The project is a tool that writes into `~/.claude`, so a test that runs a real save, restore or
undo against it is harmful, not just wrong. Today there is no occurrence, so this is a guard against a
future one.

## Scope to decide

- Make it loud: a fixture that, at the start and end of each test, asserts `paths_mod._home()` still returns the fake home and the runner is still refused, so a test that undid them fails with a clear message.
- OR make it impossible: keep the isolation patches on a separate object that the test cannot reach (a session-level patch, or a `MonkeyPatch()` created inside the fixture and not exposed as `monkeypatch`), so `monkeypatch.undo()` touches only the test's own patches.
- OR add a repository check (a test that reads `tests/*.py` and fails on `monkeypatch.undo(`), like the existing source-reading tests (`tests/test_source_references.py`).
- Either way, do not write a test that calls `monkeypatch.undo()` to prove it; the proof would run against the real home.

No code change made by this ticket. It is an observation on the record.
