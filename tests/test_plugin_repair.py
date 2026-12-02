"""A broken plugin environment is rebuilt, and a new one must run before it is used.

The reviewer's scenario: the marker matches, but the environment's Python
exits 1 (ModuleNotFoundError after the base interpreter changed in place).
The start hook then schedules a rebuild under the usual lock and back-off
and tells the user once a day. The installer checks that a new environment
starts before it switches to it. Every process is a fake.
"""

import json
import os
import sys
from pathlib import Path

import pytest

from tests.plugin_fakes import (
    CURRENT_ENVIRONMENT,
    DAY_SECONDS,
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
    system_message,
)
import config_history_hook as hook  # noqa: E402
import config_history_state as state  # noqa: E402
from config_history_install_records import InstallLock  # noqa: E402
from config_history_installer import INSTALL_TIME_BUDGET_SECONDS  # noqa: E402
from config_history_install_records import STALE_LOCK_SECONDS  # noqa: E402

NEW_ENVIRONMENT = "venv-1800000000"
MODULE_NOT_FOUND = "ModuleNotFoundError: No module named 'claude_cfg'"


@pytest.fixture(autouse=True)
def no_bytecode_in_scripts(monkeypatch):
    monkeypatch.setattr(sys, "dont_write_bytecode", True)


@pytest.fixture
def current_plugin(tmp_path):
    """An environment that matches this plugin version, in use."""
    env = make_plugin_env(tmp_path)
    paths = install_environment(env)
    state.write_pointer_file(paths, paths.environment_python(CURRENT_ENVIRONMENT))
    return env, paths


def broken_runner(returncode=1, stderr=MODULE_NOT_FOUND):
    return FakeRunner(lambda args: CommandResult(returncode, "", stderr))


def failing_rebuild(env, paths, clock):
    """A background rebuild whose pip step fails, as the spawned install would."""
    InstallLock(paths.lock_file, clock).try_acquire()
    runner = FakeRunner(fake_install_responder(paths, {}, fail_on="pip"))
    run_main(env, "install", runner=runner, clock=clock)


# The start hook

@pytest.mark.parametrize("tool_set_up", [False, True])
def test_broken_environment_schedules_a_rebuild_and_tells_the_user(current_plugin, tool_set_up):
    env, paths = current_plugin
    if tool_set_up:
        set_up_tool(env)
    spawner = FakeSpawner()
    output = run_main(env, "start", runner=broken_runner(), spawner=spawner)
    notice = hook.REPAIR_NOTICE if tool_set_up else hook.NOT_SET_UP_REPAIR_NOTICE
    assert system_message(output) == notice.format(log_file=paths.log_file)
    if not tool_set_up:
        assert "continues" not in notice and "/config-history:setup" in notice
    assert len(spawner.spawns) == 1
    assert spawner.spawns[0]["args"][-1] == "install"
    assert os.path.exists(paths.lock_file)
    assert MODULE_NOT_FOUND in Path(paths.log_file).read_text()


def test_environment_that_cannot_be_started_is_rebuilt(current_plugin):
    env, _paths = current_plugin
    spawner = FakeSpawner()
    run_main(env, "start", runner=broken_runner(127, "No such file or directory"), spawner=spawner)
    assert len(spawner.spawns) == 1


def test_timed_out_start_hook_is_not_a_broken_environment(current_plugin):
    env, paths = current_plugin
    spawner = FakeSpawner()
    output = run_main(env, "start", runner=broken_runner(124, "timed out after 12 seconds"),
                      spawner=spawner)
    assert output == "" and spawner.spawns == []
    assert not os.path.exists(paths.lock_file)
    assert "timed out" in Path(paths.log_file).read_text()


def test_second_start_while_the_rebuild_runs_is_quiet(current_plugin):
    env, paths = current_plugin
    clock = FakeClock()
    run_main(env, "start", runner=broken_runner(), clock=clock)
    clock.now += 30
    spawner = FakeSpawner()
    assert run_main(env, "start", runner=broken_runner(), spawner=spawner, clock=clock) == ""
    assert spawner.spawns == []


def test_repair_notice_shows_at_most_once_a_day(current_plugin):
    env, paths = current_plugin
    clock = FakeClock()
    run_main(env, "start", runner=broken_runner(), clock=clock)
    InstallLock(paths.lock_file, clock).release()
    clock.now += 60
    spawner = FakeSpawner()
    assert run_main(env, "start", runner=broken_runner(), spawner=spawner, clock=clock) == ""
    assert len(spawner.spawns) == 1, "the rebuild is tried again, without a second notice"


def test_failed_rebuild_backs_off_and_reports_once_a_day(current_plugin):
    env, paths = current_plugin
    clock = FakeClock()
    run_main(env, "start", runner=broken_runner(), clock=clock)
    failing_rebuild(env, paths, clock)
    assert Path(paths.marker_file).is_file() and state.marker_matches(paths)
    spawner = FakeSpawner()
    clock.now += 60
    assert run_main(env, "start", runner=broken_runner(), spawner=spawner, clock=clock) == ""
    assert spawner.spawns == [], "backing off after the failed rebuild"
    clock.now += DAY_SECONDS
    output = run_main(env, "start", runner=broken_runner(), spawner=spawner, clock=clock)
    assert system_message(output) == hook.REPAIR_FAILURE_NOTICE.format(log_file=paths.log_file)
    assert len(spawner.spawns) == 1, "a day later the back-off allows a new try"


def test_failed_rebuild_never_claims_the_installed_version_keeps_working(current_plugin):
    env, paths = current_plugin
    clock = FakeClock()
    failing_rebuild(env, paths, clock)
    clock.now += HOUR_SECONDS
    output = run_main(env, "start", runner=broken_runner(), clock=clock)
    assert "keeps using the installed version" not in output


def test_working_environment_still_passes_its_output_through(current_plugin):
    env, _paths = current_plugin
    tool_output = '{"systemMessage": "config-history: saved version 4."}\n'
    spawner = FakeSpawner()
    runner = FakeRunner(lambda args: CommandResult(0, tool_output, ""))
    assert run_main(env, "start", runner=runner, spawner=spawner) == tool_output
    assert spawner.spawns == []


# The installer

def version_check_responder(paths, version_check_result):
    """Builds the environment, then answers the new Python's version check."""
    build = fake_install_responder(paths, {})

    def respond(args):
        if args[-1] == "--version":
            return version_check_result
        return build(args)
    return respond


def test_installer_checks_the_new_environment_starts_before_switching(current_plugin):
    env, paths = current_plugin
    marker_before = Path(paths.marker_file).read_text()
    old_python = paths.environment_python(CURRENT_ENVIRONMENT)
    runner = FakeRunner(version_check_responder(paths, CommandResult(1, "", MODULE_NOT_FOUND)))
    run_main(env, "install", runner=runner)
    commands = [call["args"] for call in runner.calls]
    new_python = paths.environment_python(NEW_ENVIRONMENT)
    assert [new_python, "-I", "-m", "claude_cfg", "--version"] in commands
    assert [new_python, "-I", "-m", "claude_cfg", "session-hook", "start"] not in commands
    assert Path(paths.marker_file).read_text() == marker_before
    assert Path(paths.pointer_file).read_text() == old_python + "\n"
    assert not os.path.exists(paths.environment_dir(NEW_ENVIRONMENT))
    status = json.loads(Path(paths.status_file).read_text())
    assert status["state"] == "failed" and "start" in status["reason"]
    assert MODULE_NOT_FOUND in Path(paths.log_file).read_text()


def test_installer_switches_after_a_passing_version_check(current_plugin):
    env, paths = current_plugin
    runner = FakeRunner(version_check_responder(paths, CommandResult(0, "config-history 0.3.0\n", "")))
    run_main(env, "install", runner=runner)
    commands = [call["args"] for call in runner.calls]
    new_python = paths.environment_python(NEW_ENVIRONMENT)
    check = commands.index([new_python, "-I", "-m", "claude_cfg", "--version"])
    save = commands.index([new_python, "-I", "-m", "claude_cfg", "session-hook", "start"])
    assert check < save
    assert state.installed_python(paths) == new_python
    assert not os.path.exists(paths.status_file)


def first_save_responder(paths, first_save_result):
    build = fake_install_responder(paths, {})

    def respond(args):
        if args[-2:] == ["session-hook", "start"]:
            return first_save_result
        return build(args)
    return respond


def test_failed_first_save_is_recorded_so_rebuilds_back_off(current_plugin):
    env, paths = current_plugin
    runner = FakeRunner(first_save_responder(paths, CommandResult(1, "", MODULE_NOT_FOUND)))
    run_main(env, "install", runner=runner)
    status = json.loads(Path(paths.status_file).read_text())
    assert status["state"] == "failed" and "first save" in status["reason"]


def test_timed_out_first_save_is_not_a_failure(current_plugin):
    env, paths = current_plugin
    runner = FakeRunner(first_save_responder(paths, CommandResult(124, "", "timed out")))
    run_main(env, "install", runner=runner)
    assert not os.path.exists(paths.status_file)


def test_install_lock_outlives_the_whole_install_with_the_version_check():
    assert STALE_LOCK_SECONDS > INSTALL_TIME_BUDGET_SECONDS
