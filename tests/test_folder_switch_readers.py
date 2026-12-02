"""A folder switch never drops what opens the versions it leaves behind.

A switch that writes a config without the old passphrase or key file keeps
a copy of the old config first. The keys that open versions left encrypted
also include ``CLAUDE_CFG_PASSPHRASE`` and the passphrase in that copy, and
the newest encrypted version that exists only in the target is opened too.
"""

import json

import pytest
from typer.testing import CliRunner

from claude_cfg import config as cfg_mod
from claude_cfg.cli import app, output
from claude_cfg.history_key_file import write_new_key_file
from claude_cfg.passphrase import PASSPHRASE_ENV_VAR
from claude_cfg.passphrase_verifier import create_verifier
from claude_cfg.paths import claude_dir, computer_id_file, config_dir, config_file, history_dir, history_key_file
from tests.setup_helpers import set_up_default_history


@pytest.fixture(autouse=True)
def set_up_default_history_here(isolated_home):
    """Every test here starts on a computer set up with the default local
    history, as ``folder use-default`` leaves it: nothing is saved before
    setup (decision row 34)."""
    set_up_default_history()


runner = CliRunner()
SAVED_PASSPHRASE = "pw-only-here"
BACKUP_NAME = "config.before-history-folder.json"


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
    _write_settings(value)
    code, text = _run("save", message)
    assert code == 0, text


def _write_settings(value):
    claude_dir().mkdir(parents=True, exist_ok=True)
    (claude_dir() / "settings.json").write_text(json.dumps({"v": value}))


def _encryption():
    return json.loads(config_file().read_text())["encryption"]


def _local_path():
    return json.loads(config_file().read_text())["local"]["path"]


def _with_passphrase(passphrase=SAVED_PASSPHRASE, saved=True):
    cfg = set_up_default_history()
    cfg["encryption"] = {"enabled": True, "passphrase_verifier": create_verifier(passphrase)}
    if saved:
        cfg["encryption"]["passphrase"] = passphrase
    cfg_mod.save(cfg)


def _restored_value(point):
    code, text = _run("restore", "--point", point)
    assert code == 0, text
    return json.loads((claude_dir() / "settings.json").read_text())["v"]


def _subfolder(drive):
    return drive / computer_id_file().read_text().strip()


def _remove_version(history, number):
    for path in (history / "snapshots").iterdir():
        if path.name.startswith(f"{number:03d}_"):
            path.unlink()


# ---- R2 (a): a copy of the old config before a switch drops a key --------

@pytest.mark.parametrize("option", ["--no-encrypt", "--encrypt"])
def test_dropping_a_saved_passphrase_keeps_a_copy_of_the_old_config(tmp_path, option):
    _with_passphrase()
    _save(1, "first")
    old_config = config_file().read_bytes()
    code, text = _run("folder", "use", _folder(tmp_path), option)
    assert code == 0, text
    backup = config_dir() / BACKUP_NAME
    assert backup.read_bytes() == old_config
    assert f"A copy of the old config is at {backup}. It keeps the settings this switch replaced." in text
    assert SAVED_PASSPHRASE not in text


def test_dropping_a_key_file_other_than_the_tools_keeps_a_copy(tmp_path):
    other_key = tmp_path / "keys" / "older.key"
    other_key.parent.mkdir()
    write_new_key_file(other_key)
    cfg = set_up_default_history()
    cfg["encryption"] = {"enabled": True, "key_file": str(other_key)}
    cfg_mod.save(cfg)
    _save(1, "first")
    code, text = _run("folder", "use", _folder(tmp_path), "--no-encrypt")
    assert code == 0, text
    assert json.loads((config_dir() / BACKUP_NAME).read_text())["encryption"]["key_file"] == str(other_key)


def test_a_switch_that_keeps_every_key_writes_no_copy(tmp_path):
    _save(1, "first")
    assert _run("folder", "use", _folder(tmp_path), "--encrypt")[0] == 0
    code, text = _run("folder", "use-default")
    assert code == 0, text
    assert not (config_dir() / BACKUP_NAME).exists() and "A copy of the old config" not in text


# ---- R2 (b), (c), (d): the way back opens the passphrase versions ---------

def test_going_back_after_a_dropped_passphrase_restores_old_versions_with_no_steps(tmp_path):
    _with_passphrase()
    _save(1, "first")
    drive = _folder(tmp_path)
    assert _run("folder", "use", drive, "--no-encrypt")[0] == 0
    assert "passphrase" not in _encryption()
    _save(2, "second")
    code, text = _run("folder", "use-default")
    assert code == 0, text
    assert _encryption()["passphrase"] == SAVED_PASSPHRASE
    assert _restored_value(1) == 1


def test_the_way_back_with_the_passphrase_only_in_the_variable(tmp_path, monkeypatch):
    _with_passphrase("env-pw", saved=False)
    monkeypatch.setenv(PASSPHRASE_ENV_VAR, "env-pw")
    _save(1, "first")
    assert _run("folder", "use", _folder(tmp_path), "--encrypt")[0] == 0
    _save(2, "second")
    code, text = _run("folder", "use-default")
    assert code == 0, text
    assert "passphrase" not in _encryption() and "key_file" not in _encryption()
    assert _restored_value(1) == 1


def test_no_key_for_a_version_names_both_the_key_file_and_the_passphrase(tmp_path):
    drive = _folder(tmp_path)
    _save(1, "first")
    assert _run("folder", "use", drive, "--encrypt")[0] == 0
    assert _run("folder", "use-default")[0] == 0
    history_key_file().unlink()
    code, text = _run("folder", "use", drive, "--no-encrypt")
    assert code == 1
    assert text == (
        "Version 1 is already in the target, encrypted, and no key on this computer opens it. "
        "It needs the key file or the passphrase it was saved with: give a copy of the key file "
        f"with --key-file, or set {PASSPHRASE_ENV_VAR} to the passphrase and run this again. "
        "Nothing was switched."
    )


# ---- R3: encrypted versions only the target holds --------------------------

def test_a_version_only_the_target_holds_keeps_its_key_file(tmp_path):
    assert _run("folder", "use-default", "--encrypt")[0] == 0
    _save(1, "first")
    _save(2, "second")
    drive = _folder(tmp_path)
    assert _run("folder", "use", drive, "--no-encrypt")[0] == 0
    _save(3, "third")
    _remove_version(_subfolder(drive), 1)
    _remove_version(_subfolder(drive), 2)
    newest_in_default = sorted((history_dir() / "snapshots").iterdir())[-1]
    newest_in_default.write_bytes(b"")  # a placeholder the sync app has not filled
    code, text = _run("folder", "use-default")
    assert code == 0, text
    assert _encryption() == {"enabled": False, "key_file": str(history_key_file())}
    assert _restored_value(1) == 1


def test_a_new_key_over_a_version_only_the_target_holds_is_refused(tmp_path, monkeypatch):
    _with_passphrase("env-pw", saved=False)
    monkeypatch.setenv(PASSPHRASE_ENV_VAR, "env-pw")
    _save(1, "first")
    drive = _folder(tmp_path)
    assert _run("folder", "use", drive, "--encrypt")[0] == 0
    _save(2, "second")
    _remove_version(_subfolder(drive), 1)
    code, text = _run("folder", "use-default", "--encrypt")
    assert code == 1
    assert text == (
        "Version 1 already in the target is encrypted with another key or a passphrase, or its "
        "file is damaged or not fully downloaded, so this switch would leave it unreadable. "
        "Nothing was switched."
    )
    assert _local_path() == str(_subfolder(drive))
    assert sorted(path.name[:3] for path in (history_dir() / "snapshots").iterdir()) == ["001"]


def test_going_back_without_copying_keeps_the_key_of_the_default_folders_versions(tmp_path):
    assert _run("folder", "use-default", "--encrypt")[0] == 0
    _save(1, "first")
    assert _run("folder", "use", _folder(tmp_path), "--no-encrypt")[0] == 0
    code, text = _run("folder", "use-default", "--no-copy")
    assert code == 0, text
    assert _encryption() == {"enabled": False, "key_file": str(history_key_file())}
    assert _restored_value(1) == 1


def test_no_copy_without_encryption_on_the_same_folder_keeps_the_saved_passphrase():
    _with_passphrase()
    _save(1, "first")
    code, text = _run("folder", "use-default", "--no-encrypt", "--no-copy")
    assert code == 0, text
    assert _encryption()["passphrase"] == SAVED_PASSPHRASE
    assert "Nothing was copied: the history stays in the same folder." in text
    assert "on that backend" not in text
    assert _restored_value(1) == 1
