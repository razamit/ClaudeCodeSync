"""Rebuilds back off, and notices stay once a day, whichever install step fails.

The verifier's simulation: one session every 20 minutes for 72 hours, the
environment in use broken, with the real HookBootstrap and PluginInstaller
and fake processes. When the new build passed but its first save failed,
the installer cleared the status before the save recorded its failure, so
the failure count stayed at 1: 55 full rebuilds and 55 notices. When the
version check failed instead, it backed off: 7 rebuilds and 4 notices.

A start hook killed by a signal (a negative exit code) is treated like a
timeout: logged, and no rebuild.
"""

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
)
import config_history_state as state  # noqa: E402

MODULE_NOT_FOUND = "ModuleNotFoundError: No module named 'claude_cfg'"
SESSION_INTERVAL_SECONDS = 20 * 60
SIMULATED_HOURS = 72


@pytest.fixture(autouse=True)
def no_bytecode_in_scripts(monkeypatch):
    monkeypatch.setattr(sys, "dont_write_bytecode", True)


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


@pytest.mark.parametrize("signal_code", [-9, -15])
def test_start_hook_killed_by_a_signal_is_not_a_broken_environment(current_plugin, signal_code):
    env, paths = current_plugin
    spawner = FakeSpawner()
    runner = FakeRunner(lambda args: CommandResult(signal_code, "", ""))
    assert run_main(env, "start", runner=runner, spawner=spawner) == ""
    assert spawner.spawns == []
    assert "interrupted (exit code {})".format(signal_code) in Path(paths.log_file).read_text()


def test_first_save_killed_by_a_signal_is_not_recorded_as_a_failure(current_plugin):
    env, paths = current_plugin
    build = fake_install_responder(paths, {})

    def respond(args):
        if args[-2:] == ["session-hook", "start"]:
            return CommandResult(-9, "", "")
        return build(args)
    run_main(env, "install", runner=FakeRunner(respond))
    assert not Path(paths.status_file).exists()
