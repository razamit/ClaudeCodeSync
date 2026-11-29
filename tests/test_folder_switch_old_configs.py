"""Every kept copy of an old config is read for the keys it holds.

A later copy (one with no passphrase, written when a backend was replaced)
must not hide an earlier one that holds the passphrase of versions left
behind. The copies are read newest first by the time in their names, one
that cannot be read is passed over, and a passphrase a copy holds counts as
a saved one even when ``CLAUDE_CFG_PASSPHRASE`` holds the same value, so it
is carried into the new config. When only the variable opens the versions
left behind, it is never written to the config and the output says so.
"""

import json
import os
import sys
from datetime import datetime, timezone

import pytest
from typer.testing import CliRunner

from claude_cfg import config as cfg_mod
from claude_cfg.cli import app, output
from claude_cfg.config_backup import BACKUP_STEM, ConfigFileBackup
from claude_cfg.default_history import load_or_create_config
from claude_cfg.encryption import PassphraseCipher
from claude_cfg.history_key_file import write_new_key_file
from claude_cfg.passphrase import PASSPHRASE_ENV_VAR
from claude_cfg.passphrase_verifier import create_verifier
from claude_cfg.paths import claude_dir, config_dir, config_file
from claude_cfg.reading_keys import ReadingKeySources, reading_keys

runner = CliRunner()
PASSPHRASE = "pw-only-here"
ONLY_THE_VARIABLE = "The earlier versions in this folder open only while CLAUDE_CFG_PASSPHRASE is set."


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 400)


def _run(*arguments):
    result = runner.invoke(app, [str(a) for a in arguments])
    return result.exit_code, " ".join(result.output.split())


def _folder(tmp_path, name="drive"):
    folder = tmp_path / name
    folder.mkdir()
    return folder


def _save(value, message):
    claude_dir().mkdir(parents=True, exist_ok=True)
    (claude_dir() / "settings.json").write_text(json.dumps({"v": value}))
    code, text = _run("save", message)
    assert code == 0, text


def _encryption():
    return json.loads(config_file().read_text())["encryption"]


def _with_passphrase(passphrase=PASSPHRASE, saved=True):
    cfg = load_or_create_config()
    cfg["encryption"] = {"enabled": True, "passphrase_verifier": create_verifier(passphrase)}
    if saved:
        cfg["encryption"]["passphrase"] = passphrase
    cfg_mod.save(cfg)


def _copies():
    return sorted(path.name for path in config_dir().glob(f"{BACKUP_STEM}*.json"))


def _restored_value(point):
    code, text = _run("restore", "--point", point)
    assert code == 0, text
    return json.loads((claude_dir() / "settings.json").read_text())["v"]


def _passphrase_kept_in_the_first_copy_only(tmp_path):
    """Copy 1 holds the passphrase; the switch away from a backend later
    writes copy 2, which does not."""
    _with_passphrase()
    _save(1, "first")
    drive = _folder(tmp_path)
    assert _run("folder", "use", drive, "--encrypt")[0] == 0
    backend = _folder(tmp_path, "june")
    cfg_mod.save({"storage": "local", "local": {"path": str(backend)}, "tracked": ["settings.json"],
                  "encryption": {"enabled": False}})
    code, text = _run("folder", "use", drive, "--encrypt", "--replace-backend")
    assert code == 0, text
    assert len(_copies()) == 2
    return drive


def test_a_later_copy_without_the_passphrase_does_not_hide_the_earlier_one(tmp_path):
    _passphrase_kept_in_the_first_copy_only(tmp_path)
    code, text = _run("folder", "use-default")
    assert code == 0, text
    assert _encryption()["passphrase"] == PASSPHRASE
    assert _restored_value(1) == 1
    assert PASSPHRASE not in text


@pytest.mark.parametrize("damage", ["not json", "unreadable"])
def test_a_newest_copy_that_cannot_be_read_is_passed_over(tmp_path, damage):
    if damage == "unreadable" and (sys.platform == "win32" or os.geteuid() == 0):
        pytest.skip("needs POSIX modes and a user other than root")
    _passphrase_kept_in_the_first_copy_only(tmp_path)
    newest = config_dir() / f"{BACKUP_STEM}.29991231T235959.json"
    newest.write_text("{ cut short" if damage == "not json" else "{}")
    if damage == "unreadable":
        os.chmod(newest, 0)
    try:
        code, text = _run("folder", "use-default")
    finally:
        os.chmod(newest, 0o600)
    assert code == 0, text
    assert _encryption()["passphrase"] == PASSPHRASE


def test_a_folder_standing_at_a_copys_name_is_passed_over(tmp_path):
    _passphrase_kept_in_the_first_copy_only(tmp_path)
    (config_dir() / f"{BACKUP_STEM}.29991231T235959.json").mkdir()
    code, text = _run("folder", "use-default")
    assert code == 0, text
    assert _encryption()["passphrase"] == PASSPHRASE


def test_copies_are_ordered_by_the_time_in_their_names_and_the_first_one_counts_as_oldest(tmp_path):
    config_path = tmp_path / "config.json"
    config_path.write_text("{}")
    names = [f"{BACKUP_STEM}.20261130T100000-2.json", f"{BACKUP_STEM}.json",
             f"{BACKUP_STEM}.20261130T100000.json", f"{BACKUP_STEM}.20251231T235959.json"]
    for index, name in enumerate(names):
        (tmp_path / name).write_text("{}")
        os.utime(tmp_path / name, (2_000_000_000 - index, 2_000_000_000 - index))
    backup = ConfigFileBackup(config_path, clock=lambda: datetime(2026, 11, 30, tzinfo=timezone.utc))
    assert [path.name for path in backup.all_copies()] == [
        f"{BACKUP_STEM}.20261130T100000-2.json",
        f"{BACKUP_STEM}.20261130T100000.json",
        f"{BACKUP_STEM}.20251231T235959.json",
        f"{BACKUP_STEM}.json",
    ]


def test_the_key_file_an_old_copy_names_is_a_reading_key(tmp_path):
    older_key = tmp_path / "keys" / "older.key"
    older_key.parent.mkdir()
    write_new_key_file(older_key)
    copy = tmp_path / f"{BACKUP_STEM}.json"
    copy.write_text(json.dumps({"encryption": {"enabled": True, "key_file": str(older_key)}}))
    sources = ReadingKeySources(tmp_path / "tool.key", PassphraseCipher, environment={}, old_configs=(copy,))
    found = reading_keys({"encryption": {"enabled": False}}, sources)
    assert [key.settings for key in found] == [{"key_file": str(older_key)}]


def test_the_key_file_named_in_the_old_config_copy_is_found_on_the_way_back(tmp_path):
    older_key = tmp_path / "keys" / "older.key"
    older_key.parent.mkdir()
    write_new_key_file(older_key)
    cfg = load_or_create_config()
    cfg["encryption"] = {"enabled": True, "key_file": str(older_key)}
    cfg_mod.save(cfg)
    _save(1, "first")
    assert _run("folder", "use", _folder(tmp_path), "--encrypt")[0] == 0
    assert _encryption()["key_file"] != str(older_key)
    _save(2, "second")
    code, text = _run("folder", "use-default")
    assert code == 0, text
    assert _encryption() == {"enabled": False, "key_file": str(older_key)}
    assert _restored_value(1) == 1


def test_a_saved_passphrase_also_in_the_variable_is_carried_as_a_saved_one(tmp_path, monkeypatch):
    _with_passphrase()
    _save(1, "first")
    assert _run("folder", "use", _folder(tmp_path), "--encrypt")[0] == 0
    monkeypatch.setenv(PASSPHRASE_ENV_VAR, PASSPHRASE)
    code, text = _run("folder", "use-default")
    assert code == 0, text
    assert _encryption()["passphrase"] == PASSPHRASE
    assert ONLY_THE_VARIABLE not in text
    monkeypatch.delenv(PASSPHRASE_ENV_VAR)
    assert _restored_value(1) == 1


def test_versions_that_open_only_with_the_variable_are_named_and_the_value_is_not_saved(tmp_path, monkeypatch):
    _with_passphrase("env-pw", saved=False)
    monkeypatch.setenv(PASSPHRASE_ENV_VAR, "env-pw")
    _save(1, "first")
    assert _run("folder", "use", _folder(tmp_path), "--encrypt")[0] == 0
    _save(2, "second")
    code, text = _run("folder", "use-default")
    assert code == 0, text
    assert ONLY_THE_VARIABLE in text
    assert "env-pw" not in config_file().read_text() and "env-pw" not in text
