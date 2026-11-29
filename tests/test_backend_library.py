"""A backend whose library is not installed says what the user can do about it.

The plugin's private environment has no backend libraries (boto3, requests,
paramiko). A 0.2 user whose config uses s3, r2, gist or sftp then gets a
message that says the plugin keeps a local history only and that the
backend works through the ``claude-cfg`` command line tool, with the exact
pip extra. The session-start notice never tells them to save with a command
that cannot work. Each library is hidden with ``sys.modules[name] = None``,
which makes its import fail as if it were not installed.
"""

import json
import sys

import pytest
from typer.testing import CliRunner

from claude_cfg import config as cfg_mod
from claude_cfg import core
from claude_cfg.autosave_manager import REASON_LIMIT
from claude_cfg.backend_library import BACKEND_LIBRARIES, missing_library_message
from claude_cfg.cli import app
from claude_cfg.errors import BackendLibraryMissingError, ClaudeCfgError
from claude_cfg.paths import claude_dir
from claude_cfg.program_name import PROGRAM_NAME_ENV
from claude_cfg.providers import get_provider
from tests.sync_helpers import write_files

runner = CliRunner()

BACKENDS = {
    "s3": ("boto3", "s3", {"access_key": "AK", "secret_key": "SK", "bucket": "b"}),
    "r2": ("boto3", "s3", {"account_id": "acct", "access_key": "AK", "secret_key": "SK", "bucket": "b"}),
    "gist": ("requests", "gist", {"token": "tok", "gist_id": ""}),
    "sftp": ("paramiko", "sftp", {"host": "127.0.0.1", "username": "u", "remote_path": "/x"}),
}


def backend_config(storage):
    return {"storage": storage, storage: dict(BACKENDS[storage][2]),
            "tracked": ["settings.json", "CLAUDE.md"]}


@pytest.fixture
def plugin_name(monkeypatch):
    monkeypatch.setenv(PROGRAM_NAME_ENV, "config-history")


def hide_library(monkeypatch, module_name):
    monkeypatch.setitem(sys.modules, module_name, None)


@pytest.mark.parametrize("storage", sorted(BACKENDS))
def test_plugin_message_names_local_history_and_the_cli_extra(storage, plugin_name, monkeypatch):
    module_name, extra, _ = BACKENDS[storage]
    hide_library(monkeypatch, module_name)
    with pytest.raises(BackendLibraryMissingError) as raised:
        get_provider(backend_config(storage))
    message = str(raised.value)
    assert isinstance(raised.value, ClaudeCfgError) and isinstance(raised.value, ImportError)
    assert "keeps a local history only" in message
    assert module_name in message and f"The {storage} backend" in message
    assert "claude-cfg command line tool" in message
    assert f"pip install 'claude-cfg[{extra}]'" in message


@pytest.mark.parametrize("storage", sorted(BACKENDS))
def test_cli_message_names_the_extra_without_the_plugin(storage, monkeypatch):
    module_name, extra, _ = BACKENDS[storage]
    hide_library(monkeypatch, module_name)
    with pytest.raises(BackendLibraryMissingError) as raised:
        get_provider(backend_config(storage))
    message = str(raised.value)
    assert f"pip install 'claude-cfg[{extra}]'" in message
    assert "plugin" not in message


@pytest.mark.parametrize("program", ["config-history", "claude-cfg"])
def test_every_message_fits_an_auto_save_failure_line(program, monkeypatch):
    monkeypatch.setenv(PROGRAM_NAME_ENV, program)
    for storage, library in BACKEND_LIBRARIES.items():
        assert len(missing_library_message(storage, library)) <= REASON_LIMIT


def test_plugin_save_prints_the_message_as_one_plain_line(plugin_name, monkeypatch, isolated_home):
    hide_library(monkeypatch, "boto3")
    write_files(claude_dir(), {"settings.json": "{}"})
    cfg_mod.save(backend_config("r2"))
    result = runner.invoke(app, ["save"])
    assert result.exit_code == 1
    assert "ImportError" not in result.output
    assert "keeps a local history only" in result.output
    assert "claude-cfg[s3]" in " ".join(result.output.split())


def start_message():
    result = runner.invoke(app, ["session-hook", "start"])
    assert result.exit_code == 0
    return json.loads(result.output.strip())["systemMessage"]


def saved_then_switched_to(storage, isolated_home):
    """A history saved through a local backend, then the config moved to ``storage``
    (None keeps the local backend)."""
    write_files(claude_dir(), {"settings.json": "{}", "CLAUDE.md": "# one"})
    local = {"storage": "local", "tracked": ["settings.json", "CLAUDE.md"],
             "local": {"path": str(isolated_home / "store")}}
    core.push("one", local, get_provider(local))
    cfg_mod.save(backend_config(storage) if storage else local)


def test_start_notice_for_changes_names_a_save_that_can_work(plugin_name, monkeypatch, isolated_home):
    saved_then_switched_to("r2", isolated_home)
    hide_library(monkeypatch, "boto3")
    write_files(claude_dir(), {"CLAUDE.md": "# two"})
    message = start_message()
    assert "1 file changed since the last saved version (CLAUDE.md)" in message
    assert "/config-history:history save" not in message
    assert "`claude-cfg save` in a terminal" in message
    assert "pip install 'claude-cfg[s3]'" in message


def test_start_notice_without_a_version_names_a_save_that_can_work(plugin_name, monkeypatch, isolated_home):
    hide_library(monkeypatch, "paramiko")
    write_files(claude_dir(), {"settings.json": "{}"})
    cfg_mod.save(backend_config("sftp"))
    message = start_message()
    assert "no version of your settings is saved yet" in message
    assert "/config-history:history save" not in message
    assert "pip install 'claude-cfg[sftp]'" in message


def test_start_notice_with_the_library_installed_is_unchanged(plugin_name, isolated_home):
    saved_then_switched_to(None, isolated_home)
    write_files(claude_dir(), {"CLAUDE.md": "# two"})
    assert start_message().endswith("Save them with: /config-history:history save")


def test_failed_auto_save_shows_the_whole_message(plugin_name, monkeypatch, isolated_home):
    hide_library(monkeypatch, "requests")
    write_files(claude_dir(), {"settings.json": "{}"})
    cfg_mod.save(dict(backend_config("gist"), autosave={"enabled": True}))
    message = start_message()
    assert "auto-save failed" in message
    assert "pip install 'claude-cfg[gist]'" in message and "..." not in message
