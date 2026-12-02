"""Rebuilds back off, and notices stay once a day, whichever install step fails.

The verifier's simulation: one session every 20 minutes for 72 hours, the
environment in use broken, with the real HookBootstrap and PluginInstaller
and fake processes. When the new build passed but its first save failed,
the installer cleared the status before the save recorded its failure, so
the failure count stayed at 1: 55 full rebuilds and 55 notices. When the
version check failed instead, it backed off: 7 rebuilds and 4 notices.

A start hook stopped from outside (SIGKILL, SIGTERM, SIGINT, SIGHUP, or
Ctrl+C on Windows) is treated like a timeout: logged, and no rebuild. A
crash by any other signal is a broken environment.

A process never ends with a negative exit code on Windows, and the codes
that mean "interrupted" differ by system, so the tests that feed one pick
the system's rules with the ``posix_exit_codes`` or ``windows_exit_codes``
fixture and run the same on every system.
"""

import functools
import json
import sys
from pathlib import Path

import pytest

from tests.plugin_fakes import (
    CURRENT_ENVIRONMENT,
    HOUR_SECONDS,
    CommandResult,
    FakeClock,
    FakeRunner,
    FakeSpawner,
    fake_install_responder,
    install_environment,
    make_plugin_env,
    run_main,
    set_up_tool,
)
import config_history_process  # noqa: E402
import config_history_state as state  # noqa: E402
from config_history_process import WINDOWS_CONTROL_C_EXIT, was_interrupted  # noqa: E402

MODULE_NOT_FOUND = "ModuleNotFoundError: No module named 'claude_cfg'"
SESSION_INTERVAL_SECONDS = 20 * 60
SIMULATED_HOURS = 72


@pytest.fixture(autouse=True)
def no_bytecode_in_scripts(monkeypatch):
    monkeypatch.setattr(sys, "dont_write_bytecode", True)


def judge_exit_codes_as(monkeypatch, windows):
    """Make every CommandResult judge its exit code by one system's rules,
    whatever system runs the test."""
    judged = functools.partial(was_interrupted, windows=windows)
    monkeypatch.setattr(config_history_process, "was_interrupted", judged)


@pytest.fixture
def posix_exit_codes(monkeypatch):
    judge_exit_codes_as(monkeypatch, windows=False)


@pytest.fixture
def windows_exit_codes(monkeypatch):
    judge_exit_codes_as(monkeypatch, windows=True)


@pytest.fixture
def current_plugin(tmp_path):
    env = make_plugin_env(tmp_path)
    paths = install_environment(env)
    state.write_pointer_file(paths, paths.environment_python(CURRENT_ENVIRONMENT))
    return env, paths


def broken_start_hook():
    return FakeRunner(lambda args: CommandResult(1, "", MODULE_NOT_FOUND))


def install_responder(paths, failing_step):
    """A build that passes until ``failing_step`` ("--version" or "start") exits 1."""
    build = fake_install_responder(paths, {})

    def respond(args):
        if args[-1] == failing_step:
            return CommandResult(1, "", MODULE_NOT_FOUND)
        return build(args)
    return respond


def simulate_sessions(env, paths, failing_step):
    """Start a session every 20 minutes from hour 0 to hour 72, both
    included; run each spawned install at once."""
    clock = FakeClock()
    rebuilds = notices = 0
    for _ in range(SIMULATED_HOURS * HOUR_SECONDS // SESSION_INTERVAL_SECONDS + 1):
        spawner = FakeSpawner()
        if run_main(env, "start", runner=broken_start_hook(), spawner=spawner, clock=clock):
            notices += 1
        if spawner.spawns:
            rebuilds += 1
            install_runner = FakeRunner(install_responder(paths, failing_step))
            run_main(env, "install", runner=install_runner, clock=clock)
        clock.now += SESSION_INTERVAL_SECONDS
    return rebuilds, notices


def test_failing_version_check_backs_off(current_plugin):
    env, paths = current_plugin
    assert simulate_sessions(env, paths, "--version") == (7, 4)


def test_failing_first_save_backs_off_the_same_way(current_plugin):
    env, paths = current_plugin
    assert simulate_sessions(env, paths, "start") == (7, 4)
    status = json.loads(Path(paths.status_file).read_text())
    assert status["failure_count"] == 7


def test_passing_first_save_still_clears_a_recorded_failure(current_plugin):
    env, paths = current_plugin
    clock = FakeClock()
    run_main(env, "install", runner=FakeRunner(install_responder(paths, "--version")), clock=clock)
    assert Path(paths.status_file).is_file()
    clock.now += HOUR_SECONDS
    run_main(env, "install", runner=FakeRunner(install_responder(paths, "never")), clock=clock)
    assert not Path(paths.status_file).exists()


def first_save_stopped_by(paths, interrupted_code):
    """A build that passes, whose first save is stopped with ``interrupted_code``."""
    build = fake_install_responder(paths, {})

    def respond(args):
        if args[-2:] == ["session-hook", "start"]:
            return CommandResult(interrupted_code, "", "")
        return build(args)
    return FakeRunner(respond)


# A stop from outside, as each system reports it: SIGKILL on POSIX (a
# negative signal number), Ctrl+C or a closed console on Windows.
INTERRUPTED_ON_EACH_SYSTEM = [
    pytest.param(False, -9, id="posix-sigkill"),
    pytest.param(True, WINDOWS_CONTROL_C_EXIT, id="windows-ctrl-c"),
]


@pytest.mark.usefixtures("posix_exit_codes")
@pytest.mark.parametrize("signal_code", [-9, -15])
def test_start_hook_killed_by_a_signal_is_not_a_broken_environment(current_plugin, signal_code):
    env, paths = current_plugin
    spawner = FakeSpawner()
    runner = FakeRunner(lambda args: CommandResult(signal_code, "", ""))
    assert run_main(env, "start", runner=runner, spawner=spawner) == ""
    assert spawner.spawns == []
    assert "interrupted (exit code {})".format(signal_code) in Path(paths.log_file).read_text()


@pytest.mark.usefixtures("windows_exit_codes")
def test_start_hook_stopped_by_ctrl_c_on_windows_is_not_a_broken_environment(current_plugin):
    env, paths = current_plugin
    spawner = FakeSpawner()
    runner = FakeRunner(lambda args: CommandResult(WINDOWS_CONTROL_C_EXIT, "", ""))
    assert run_main(env, "start", runner=runner, spawner=spawner) == ""
    assert spawner.spawns == []
    logged = "interrupted (exit code {})".format(WINDOWS_CONTROL_C_EXIT)
    assert logged in Path(paths.log_file).read_text()


@pytest.mark.usefixtures("windows_exit_codes")
@pytest.mark.parametrize("posix_signal_code", [-9, -2])
def test_a_negative_code_on_windows_is_not_taken_as_interrupted(current_plugin, posix_signal_code):
    """No process on Windows ends with a negative code, so one there is
    an ordinary failure and the environment is rebuilt."""
    env, paths = current_plugin
    spawner = FakeSpawner()
    runner = FakeRunner(lambda args: CommandResult(posix_signal_code, "", ""))
    run_main(env, "start", runner=runner, spawner=spawner)
    assert len(spawner.spawns) == 1


@pytest.mark.parametrize("windows, interrupted_code", INTERRUPTED_ON_EACH_SYSTEM)
def test_first_save_killed_by_a_signal_is_not_recorded_as_a_failure(
        current_plugin, monkeypatch, windows, interrupted_code):
    judge_exit_codes_as(monkeypatch, windows)
    env, paths = current_plugin
    run_main(env, "install", runner=first_save_stopped_by(paths, interrupted_code))
    assert not Path(paths.status_file).exists()


@pytest.mark.usefixtures("posix_exit_codes")
@pytest.mark.parametrize("signal_code", [-1, -2])
def test_ctrl_c_and_a_closed_terminal_also_count_as_interrupted(current_plugin, signal_code):
    env, paths = current_plugin
    spawner = FakeSpawner()
    runner = FakeRunner(lambda args: CommandResult(signal_code, "", ""))
    assert run_main(env, "start", runner=runner, spawner=spawner) == ""
    assert spawner.spawns == []


@pytest.mark.usefixtures("posix_exit_codes")
@pytest.mark.parametrize("crash_code", [-11, -6, -10, -4])
def test_a_crash_by_another_signal_rebuilds_the_environment(current_plugin, crash_code):
    """SIGSEGV, SIGABRT, SIGBUS or SIGILL from a native module happens at
    every start, so waiting never helps; the environment is rebuilt."""
    env, paths = current_plugin
    spawner = FakeSpawner()
    runner = FakeRunner(lambda args: CommandResult(crash_code, "", ""))
    run_main(env, "start", runner=runner, spawner=spawner)
    assert len(spawner.spawns) == 1


@pytest.mark.parametrize("returncode, windows, expected", [
    (0xC000013A, True, True), (124, True, True), (-9, True, False), (1, True, False),
    (0xC0000005, True, False), (0xC000013A, False, False), (-9, False, True), (-15, False, True),
    (-11, False, False), (124, False, True), (1, False, False),
])
def test_what_counts_as_interrupted_on_each_system(returncode, windows, expected):
    assert was_interrupted(returncode, windows=windows) is expected


@pytest.mark.parametrize("windows, interrupted_code", INTERRUPTED_ON_EACH_SYSTEM)
def test_an_interrupted_first_save_keeps_a_recorded_failure_count(
        current_plugin, monkeypatch, windows, interrupted_code):
    """The reviewer's run: count 3, then a first save killed with -9 removed
    the status file, so the back-off started over."""
    judge_exit_codes_as(monkeypatch, windows)
    env, paths = current_plugin
    clock = FakeClock()
    for _ in range(3):
        run_main(env, "install", runner=FakeRunner(install_responder(paths, "start")), clock=clock)
        clock.now += 24 * HOUR_SECONDS
    assert json.loads(Path(paths.status_file).read_text())["failure_count"] == 3
    run_main(env, "install", runner=first_save_stopped_by(paths, interrupted_code), clock=clock)
    assert json.loads(Path(paths.status_file).read_text())["failure_count"] == 3


@pytest.mark.parametrize("windows, interrupted_code", INTERRUPTED_ON_EACH_SYSTEM)
def test_a_healthy_start_clears_a_failure_an_interrupted_first_save_kept(
        current_plugin, monkeypatch, windows, interrupted_code):
    """A rebuild that succeeded but whose first save was interrupted kept
    ``state: failed``; nothing cleared it on later healthy starts, so the
    next plugin update showed the failure notice instead of the update one."""
    from config_history_hook import UPDATE_NOTICE

    judge_exit_codes_as(monkeypatch, windows)
    env, paths = current_plugin
    set_up_tool(env)
    clock = FakeClock()
    run_main(env, "install", runner=FakeRunner(install_responder(paths, "start")), clock=clock)
    clock.now += 24 * HOUR_SECONDS
    run_main(env, "install", runner=first_save_stopped_by(paths, interrupted_code), clock=clock)
    assert json.loads(Path(paths.status_file).read_text())["state"] == "failed"
    healthy = FakeRunner(lambda args: CommandResult(0, "", ""))
    run_main(env, "start", runner=healthy, clock=clock)
    assert not Path(paths.status_file).exists()
    Path(paths.manifest_file).write_text(json.dumps({"name": "config-history", "version": "9.9.9"}))
    started = run_main(env, "start", runner=healthy, clock=clock)
    assert json.loads(started)["systemMessage"] == UPDATE_NOTICE
