"""SessionStart and SessionEnd handling for the config-history plugin.

Stdlib only and compatible with Python 3.9. When the private environment is
installed and current, the hook runs the tool's session hook. Otherwise it
starts the install in the background, unless a failed install is backing
off, and keeps running the environment already in use, if there is one.
A current environment that cannot run the tool's start hook at all is
rebuilt the same way, under the same lock and back-off.
It prints at most one systemMessage line, so the session is never blocked.
Before the user has set the tool up (no config file in the tool's folder),
the install notices say to type /config-history:setup once the install has
finished, and an update is not announced, since nothing was being saved.
"""

from __future__ import annotations

import json
from enum import Enum
from typing import Callable, List, Mapping, Optional

from config_history_install_records import InstallLock, InstallStatus
from config_history_process import (
    CommandResult,
    session_hook_command,
    tool_environment,
)
from config_history_state import (
    BootstrapPaths,
    Clock,
    install_target,
    installed_python,
    marker_matches,
    tool_is_set_up,
    write_pointer_file,
)

# "Installing" is the first-use build of the private Python environment;
# "set up" is only the user's choice of where to save (decision row 35).
SETUP_NOTICE = (
    "config-history is installing for first use (about a minute). "
    "Saving starts when it finishes."
)
UPDATE_NOTICE = (
    "config-history is updating after a plugin update (about a minute). "
    "The installed version keeps saving until the update is ready."
)
STILL_SETTING_UP_NOTICE = (
    "config-history is still installing. Saving starts when it finishes."
)
# The same two, before the user has set the tool up (no config file): it
# saves nothing until then (decision row 34), so the one line says what to
# type once the install has finished.
_TYPE_SETUP_AFTER_INSTALL = (
    "Once that has finished, type /config-history:setup to choose where to save. "
    "Nothing is saved until then."
)
NOT_SET_UP_SETUP_NOTICE = (
    "config-history is installing for first use (about a minute). " + _TYPE_SETUP_AFTER_INSTALL
)
NOT_SET_UP_STILL_SETTING_UP_NOTICE = "config-history is still installing. " + _TYPE_SETUP_AFTER_INSTALL
FAILURE_NOTICE = (
    "config-history could not finish installing and tries again later in the background. "
    "Details: {log_file}"
)
UPDATE_FAILURE_NOTICE = (
    "config-history could not install its update and keeps using the installed version. "
    "It tries again later in the background. Details: {log_file}"
)
_REPAIR_START = (
    "config-history could not start its private Python environment and is rebuilding it "
    "in the background (about a minute). "
)
REPAIR_NOTICE = _REPAIR_START + "Saving continues when it finishes. Details: {log_file}"
NOT_SET_UP_REPAIR_NOTICE = (
    _REPAIR_START + "Once that has finished, type /config-history:setup to choose where to save. "
    "Details: {log_file}"
)
REPAIR_FAILURE_NOTICE = (
    "config-history cannot start its private Python environment and could not rebuild it, "
    "so it is not saving versions. It tries again later in the background. Details: {log_file}"
)
# The hook gets 15 s from Claude Code (hooks/hooks.json). The tool's own
# start hook gets 12 s of that, which leaves time for the shell launcher and
# this script. Inside the 12 s the tool spends at most 9 s on its remote
# check and auto-save (see claude_cfg/session_hook_manager.py).
START_HOOK_TIMEOUT_SECONDS = 12

TextSink = Callable[[str], None]


class InstallPurpose(Enum):
    """Why an install starts: the notice and the failure wording depend on it."""

    SETUP = "setup"  # no environment yet
    UPDATE = "update"  # an environment for another plugin version or root
    REPAIR = "repair"  # the environment in use matches but cannot run the tool


_FAILURE_TEMPLATES = {
    InstallPurpose.SETUP: FAILURE_NOTICE,
    InstallPurpose.UPDATE: UPDATE_FAILURE_NOTICE,
    InstallPurpose.REPAIR: REPAIR_FAILURE_NOTICE,
}


class HookBootstrap:
    """Decides what a SessionStart or SessionEnd hook does."""

    def __init__(self, paths: BootstrapPaths, runner, spawner, clock: Clock,
                 env: Mapping[str, str], emit: TextSink, log: TextSink,
                 install_command: List[str]):
        self._paths = paths
        self._runner = runner
        self._spawner = spawner
        self._clock = clock
        self._tool_env = tool_environment(env)
        self._emit = emit
        self._log = log
        self._install_command = install_command
        self._status = InstallStatus(paths.status_file)

    def handle(self, hook_event: str) -> None:
        if hook_event == "start":
            self._handle_start()
        elif hook_event == "end":
            self._handle_end()

    def _handle_start(self) -> None:
        python = installed_python(self._paths)
        if python is not None and marker_matches(self._paths):
            self._start_current_environment(python)
            return
        notice = self._schedule_install(InstallPurpose.UPDATE if python else InstallPurpose.SETUP)
        tool_message = system_message_in(self._start_hook_output(python)) if python else None
        self._emit_messages([tool_message, notice])

    def _start_current_environment(self, python: str) -> None:
        """Run the tool's start hook; rebuild an environment that cannot run it."""
        result = self._run_start_hook(python)
        if result.succeeded:
            self._clear_stale_failure()
            if result.stdout:
                self._emit(result.stdout)
            return
        if environment_is_broken(result):
            self._emit_messages([self._schedule_install(InstallPurpose.REPAIR)])
        elif result.interrupted:
            self._log("session-hook start was interrupted (exit code {}), not rebuilding".format(
                result.returncode))

    def _clear_stale_failure(self) -> None:
        """The environment for this plugin version runs the start hook, so a
        failure recorded earlier (a rebuild whose first save was interrupted,
        say) no longer holds. Clearing it lets the next update show the
        update notice instead of the failure notice."""
        if self._status.has_failure():
            self._status.clear()

    def _handle_end(self) -> None:
        """Run the end hook detached: plugin SessionEnd hooks get about 1.5 seconds."""
        python = installed_python(self._paths)
        if python is None:
            return
        command = session_hook_command(python, "end")
        self._spawner.spawn(command, self._tool_env, self._paths.log_file, self._paths.data_dir)

    def _start_hook_output(self, python: str) -> Optional[str]:
        """The tool's start hook output, or None when it failed."""
        result = self._run_start_hook(python)
        return result.stdout if result.succeeded else None

    def _run_start_hook(self, python: str) -> CommandResult:
        self._refresh_pointer_file(python)
        command = session_hook_command(python, "start")
        result = self._runner.run(command, env=self._tool_env, timeout=START_HOOK_TIMEOUT_SECONDS)
        if not result.succeeded:
            self._log("session-hook start failed (exit code {}): {}".format(
                result.returncode, result.stderr.strip()))
        return result

    def _refresh_pointer_file(self, python: str) -> None:
        try:
            write_pointer_file(self._paths, python)
        except OSError as error:
            self._log("could not write the pointer file: {}".format(error))

    def _schedule_install(self, purpose: InstallPurpose) -> Optional[str]:
        """Start the background install when allowed; return the notice for it."""
        now = self._clock()
        target = install_target(self._paths)
        if not self._status.install_allowed(now, target):
            return self._failure_notice(now, purpose)
        lock = InstallLock(self._paths.lock_file, self._clock)
        if not lock.try_acquire():
            return self._still_setting_up_notice() if purpose is InstallPurpose.SETUP else None
        notice = self._install_notice(now, purpose)
        try:
            self._spawner.spawn(
                self._install_command, self._tool_env, self._paths.log_file, self._paths.data_dir)
        except OSError as error:
            lock.release()
            self._log("could not start the install: {}".format(error))
            self._status.record_failure("could not start the install: {}".format(error), now, target)
            return None
        return notice

    def _install_notice(self, now: float, purpose: InstallPurpose) -> Optional[str]:
        """Pick the one message for a started install, or None to stay quiet."""
        if self._status.has_failure():
            return self._failure_notice(now, purpose)
        if purpose is InstallPurpose.REPAIR:
            return self._repair_notice(now)
        set_up = tool_is_set_up(self._paths)
        if purpose is InstallPurpose.UPDATE:
            return UPDATE_NOTICE if set_up else None
        return SETUP_NOTICE if set_up else NOT_SET_UP_SETUP_NOTICE

    def _still_setting_up_notice(self) -> str:
        if tool_is_set_up(self._paths):
            return STILL_SETTING_UP_NOTICE
        return NOT_SET_UP_STILL_SETTING_UP_NOTICE

    def _repair_notice(self, now: float) -> Optional[str]:
        """The rebuild notice, at most once per report interval (a day)."""
        if not self._status.notice_due(now):
            return None
        self._status.mark_reported(now)
        notice = REPAIR_NOTICE if tool_is_set_up(self._paths) else NOT_SET_UP_REPAIR_NOTICE
        return notice.format(log_file=self._paths.log_file)

    def _failure_notice(self, now: float, purpose: InstallPurpose) -> Optional[str]:
        """The failure notice, at most once per report interval (a day)."""
        if not self._status.should_report(now):
            return None
        self._status.mark_reported(now)
        return _FAILURE_TEMPLATES[purpose].format(log_file=self._paths.log_file)

    def _emit_messages(self, messages: List[Optional[str]]) -> None:
        lines = [message for message in messages if message]
        if lines:
            self._emit(json.dumps({"systemMessage": "\n".join(lines)}) + "\n")


def environment_is_broken(result: CommandResult) -> bool:
    """True when the tool's start hook failed in a way only a rebuild can fix.

    The tool promises exit code 0 from ``session-hook start``, so any other
    code means the environment cannot run it, such as a ModuleNotFoundError
    after its base Python changed, or a Python that cannot be started at all.
    A timeout (TIMEOUT_EXIT_CODE) is a slow run, and a kill, a terminate, a
    Ctrl+C or a closed terminal stopped it from outside (see
    :func:`config_history_process.was_interrupted`); neither is a broken
    environment. A crash by any other signal, such as SIGSEGV, is.
    """
    return not result.succeeded and not result.interrupted


def system_message_in(output: Optional[str]) -> Optional[str]:
    """The systemMessage text in the tool's one-line JSON output, if any."""
    if not output or not output.strip():
        return None
    try:
        parsed = json.loads(output.strip().splitlines()[-1])
    except ValueError:
        return None
    message = parsed.get("systemMessage") if isinstance(parsed, dict) else None
    return message if isinstance(message, str) and message else None
