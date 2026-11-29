"""Process helpers for the config-history plugin bootstrap.

Stdlib only and compatible with Python 3.9. The bootstrap depends on the small
runner and spawner interfaces here, so tests can pass fakes that never start a
real process.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from typing import Mapping, Optional, Sequence

from config_history_state import PROGRAM_NAME

# Environment variables that would point a child Python at the wrong packages.
_PYTHON_PATH_VARIABLES = ("PYTHONPATH", "PYTHONHOME")
# The exit codes SubprocessRunner reports for a command that ran too long and
# for one that could not be started, as the shell's timeout and exec do.
TIMEOUT_EXIT_CODE = 124
NOT_STARTED_EXIT_CODE = 127
# POSIX signals that stop a command from outside: SIGHUP (the terminal
# closed), SIGINT (Ctrl+C), SIGKILL (killed, as when the computer slept or
# the shell was closed) and SIGTERM (asked to stop). subprocess reports a
# command a signal ended as the negative signal number. Any other signal,
# such as SIGSEGV or SIGABRT from a crashing native module, says the
# environment is broken. (macOS also sends SIGKILL to a program whose code
# signature is invalid; that exit code looks the same as a kill from outside,
# so it is still taken as interrupted.)
INTERRUPTING_SIGNALS = frozenset({1, 2, 9, 15})
# STATUS_CONTROL_C_EXIT, the exit code Windows gives a process ended by
# Ctrl+C or by closing its console. subprocess reads it with
# GetExitCodeProcess, which CPython returns as an unsigned number, so it
# arrives as this positive value.
WINDOWS_CONTROL_C_EXIT = 0xC000013A


def was_interrupted(returncode: int, windows: Optional[bool] = None) -> bool:
    """True when a command with this exit code was stopped from outside
    rather than failing by itself: it ran too long, or one of the
    :data:`INTERRUPTING_SIGNALS` ended it (on Windows, Ctrl+C or a closed
    console). ``windows`` defaults to whether this system is Windows."""
    if returncode == TIMEOUT_EXIT_CODE:
        return True
    windows = os.name == "nt" if windows is None else windows
    if windows:
        return returncode == WINDOWS_CONTROL_C_EXIT
    return returncode < 0 and -returncode in INTERRUPTING_SIGNALS


@dataclass(frozen=True)
class CommandResult:
    returncode: int
    stdout: str
    stderr: str

    @property
    def succeeded(self) -> bool:
        return self.returncode == 0

    @property
    def interrupted(self) -> bool:
        """True when the command was stopped from outside (see
        :func:`was_interrupted`). That says nothing about the environment
        it ran in."""
        return was_interrupted(self.returncode)


def tool_environment(env: Mapping[str, str]) -> dict:
    """Environment for running the tool or the installer's child processes."""
    child_env = {key: value for key, value in env.items() if key not in _PYTHON_PATH_VARIABLES}
    child_env["CLAUDE_CFG_PROGRAM_NAME"] = PROGRAM_NAME
    return child_env


def session_hook_command(venv_python: str, hook_event: str) -> list:
    """Command that runs the tool's session hook isolated from the working directory."""
    return [venv_python, "-I", "-m", "claude_cfg", "session-hook", hook_event]


class SubprocessRunner:
    """Runs a command to completion and captures its output."""

    def run(
        self,
        args: Sequence[str],
        env: Mapping[str, str],
        timeout: float,
        cwd: Optional[str] = None,
    ) -> CommandResult:
        try:
            completed = subprocess.run(
                list(args),
                env=dict(env),
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return CommandResult(TIMEOUT_EXIT_CODE, "", "timed out after {} seconds".format(timeout))
        except OSError as error:
            return CommandResult(NOT_STARTED_EXIT_CODE, "", str(error))
        return CommandResult(completed.returncode, completed.stdout, completed.stderr)


class DetachedSpawner:
    """Starts a command in its own session so it outlives the hook."""

    def spawn(self, args: Sequence[str], env: Mapping[str, str], log_file: str, cwd: str) -> None:
        os.makedirs(os.path.dirname(log_file), mode=0o700, exist_ok=True)
        descriptor = os.open(log_file, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(descriptor, "a", encoding="utf-8") as log_handle:
            subprocess.Popen(
                list(args),
                env=dict(env),
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                close_fds=True,
                **_detach_options(),
            )


def _detach_options() -> dict:
    if os.name == "nt":
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
        return {"creationflags": flags}
    return {"start_new_session": True}
