"""A folder switch keeps whatever opens earlier encrypted versions, removes a
key file it made when it fails, and uses the key file before anything else."""

import json
import os
import stat
import sys

import pytest
from typer.testing import CliRunner

from claude_cfg import config as cfg_mod
from claude_cfg import history_key_file as key_mod
from claude_cfg.cli import app, output
from claude_cfg.history_key_file import read_key, write_new_key_file
from claude_cfg.passphrase import PASSPHRASE_ENV_VAR
from claude_cfg.passphrase_verifier import create_verifier
from claude_cfg.paths import claude_dir, computer_id_file, config_dir, config_file, history_dir, history_key_file
from tests.setup_helpers import set_up_default_history
from tests.sync_helpers import read_tree, write_files


@pytest.fixture(autouse=True)
def set_up_default_history_here(isolated_home):
    """Every test here starts on a computer set up with the default local
    history, as ``folder use-default`` leaves it: nothing is saved before
    setup (decision row 34)."""
    set_up_default_history()


runner = CliRunner()
POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")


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
    write_files(claude_dir(), {"settings.json": json.dumps({"v": value})})
    assert _run("save", message)[0] == 0


def _encryption():
    return json.loads(config_file().read_text())["encryption"]


def test_use_default_with_no_option_on_the_default_folder_changes_nothing():
    cfg = set_up_default_history()
    cfg["encryption"] = {"enabled": True, "passphrase": "pw-only-here", "passphrase_verifier": create_verifier("pw-only-here")}
    cfg_mod.save(cfg)
    _save(1, "first")
    _save(2, "second")
    before = config_file().read_bytes()
    code, text = _run("folder", "use-default")
    assert code == 0
    assert text == f"Already saving to {history_dir()}. Nothing was changed."
    assert config_file().read_bytes() == before
    assert _run("restore", "--point", "1", "--dry-run")[0] == 0


def test_replacing_a_backend_keeps_a_copy_of_the_old_config(tmp_path):
    june = tmp_path / "june"
    cfg_mod.save({
        "storage": "local", "local": {"path": str(june)}, "tracked": ["settings.json"],
        "encryption": {"enabled": True, "passphrase": "backend-pw", "passphrase_verifier": create_verifier("backend-pw")},
    })
    _save(1, "first")
    old_config, backend_before = config_file().read_bytes(), read_tree(june)
    code, text = _run("folder", "use", _folder(tmp_path), "--no-encrypt", "--replace-backend")
    assert code == 0, text
    copy = config_dir() / "config.before-history-folder.json"
    assert copy.read_bytes() == old_config
    assert f"A copy of the old config is at {copy}. It keeps the settings this switch replaced." in text
    assert read_tree(june) == backend_before
    if sys.platform != "win32":
        assert stat.S_IMODE(os.stat(copy).st_mode) == 0o600


def test_a_second_backup_never_overwrites_the_first(tmp_path):
    first_copy = config_dir() / "config.before-history-folder.json"
    first_copy.parent.mkdir(parents=True, exist_ok=True)
    first_copy.write_text("earlier copy")
    cfg_mod.save({"storage": "local", "local": {"path": str(tmp_path / "june")}, "tracked": ["settings.json"]})
    code, text = _run("folder", "use", _folder(tmp_path), "--no-encrypt", "--replace-backend")
    assert code == 0, text
    assert first_copy.read_text() == "earlier copy"
    copies = sorted(config_dir().glob("config.before-history-folder.*.json"))
    assert len(copies) == 1 and json.loads(copies[0].read_text())["local"]["path"] == str(tmp_path / "june")


def test_going_back_to_a_folder_left_encrypted_keeps_the_key_that_opens_it(tmp_path):
    first, second = _folder(tmp_path, "a"), _folder(tmp_path, "b")
    _save(1, "first")
    assert _run("folder", "use", first, "--encrypt")[0] == 0
    assert _run("folder", "use", second, "--no-encrypt")[0] == 0
    _save(2, "second")
    code, text = _run("folder", "use", first, "--no-encrypt")
    assert code == 0, text
    assert "1 earlier version(s) in this folder stay encrypted." in text
    assert _encryption() == {"enabled": False, "key_file": str(history_key_file())}
    code, text = _run("restore", "--point", "1")
    assert code == 0, text
    assert json.loads((claude_dir() / "settings.json").read_text()) == {"v": 1}


def test_turning_encryption_off_in_a_chosen_folder_keeps_the_configured_key_file(tmp_path):
    drive = _folder(tmp_path)
    _save(1, "first")
    assert _run("folder", "use", drive, "--encrypt")[0] == 0
    code, text = _run("folder", "use", drive, "--no-encrypt")
    assert code == 0, text
    assert _encryption() == {"enabled": False, "key_file": str(history_key_file())}
    _save(2, "second")
    code, text = _run("restore", "--point", "1")
    assert code == 0, text
    assert json.loads((claude_dir() / "settings.json").read_text()) == {"v": 1}


def test_turning_encryption_off_keeps_a_configured_key_file_other_than_the_tools(tmp_path):
    other_key = tmp_path / "keys" / "other.key"
    other_key.parent.mkdir()
    write_new_key_file(other_key)
    cfg = set_up_default_history()
    cfg["encryption"] = {"enabled": True, "key_file": str(other_key)}
    cfg_mod.save(cfg)
    _save(1, "first")
    code, text = _run("folder", "use-default", "--no-encrypt")
    assert code == 0, text
    assert _encryption() == {"enabled": False, "key_file": str(other_key)}
    assert not history_key_file().exists()
    assert _run("restore", "--point", "1", "--dry-run")[0] == 0


@POSIX_ONLY
def test_installing_a_key_copy_already_in_place_makes_it_owner_only(tmp_path):
    given = tmp_path / "copy.key"
    write_new_key_file(given)
    history_key_file().parent.mkdir(parents=True, exist_ok=True)
    history_key_file().write_bytes(given.read_bytes())
    os.chmod(history_key_file(), 0o644)
    key_mod.install_key_copy(given, history_key_file())
    assert stat.S_IMODE(os.stat(history_key_file()).st_mode) == 0o600


def test_turning_encryption_off_on_the_default_folder_keeps_the_passphrase():
    cfg = set_up_default_history()
    verifier = create_verifier("pw-only-here")
    cfg["encryption"] = {"enabled": True, "passphrase": "pw-only-here", "passphrase_verifier": verifier}
    cfg_mod.save(cfg)
    _save(1, "first")
    code, text = _run("folder", "use-default", "--no-encrypt")
    assert code == 0, text
    assert _encryption() == {"enabled": False, "passphrase": "pw-only-here", "passphrase_verifier": verifier}
    assert "pw-only-here" not in text
    _save(2, "second")
    assert _run("restore", "--point", "1")[0] == 0
    assert json.loads((claude_dir() / "settings.json").read_text()) == {"v": 1}


def test_a_key_made_for_a_refused_switch_is_removed_so_the_right_key_works(tmp_path):
    drive = _folder(tmp_path)
    _save(1, "first")
    assert _run("folder", "use", drive, "--encrypt")[0] == 0
    backup = tmp_path / "password-manager-copy.key"
    backup.write_bytes(history_key_file().read_bytes())
    assert _run("folder", "use-default")[0] == 0
    history_key_file().unlink()
    code, text = _run("folder", "use", drive, "--encrypt")
    assert code == 1 and "does not open with this key" in text
    assert not history_key_file().exists()
    code, text = _run("folder", "use", drive, "--key-file", backup)
    assert code == 0, text
    assert read_key(history_key_file()) == read_key(backup)


@POSIX_ONLY
def test_a_key_file_that_existed_before_is_never_removed(tmp_path):
    write_new_key_file(history_key_file())
    before = history_key_file().read_bytes()
    drive = _folder(tmp_path)
    os.chmod(drive, 0o500)
    try:
        code, _ = _run("folder", "use", drive, "--encrypt")
    finally:
        os.chmod(drive, 0o700)
    assert code == 1
    assert history_key_file().read_bytes() == before


@POSIX_ONLY
def test_a_failed_first_switch_removes_the_id_and_key_it_made(tmp_path):
    drive = _folder(tmp_path)
    _save(1, "first")
    os.chmod(drive, 0o500)
    try:
        code, text = _run("folder", "use", drive, "--encrypt")
    finally:
        os.chmod(drive, 0o700)
    assert code == 1
    assert text == f"This computer cannot write to {drive}. Nothing was switched."
    assert not history_key_file().exists() and not computer_id_file().exists()
    assert list(drive.iterdir()) == []


def test_the_key_file_wins_over_the_environment_variable(tmp_path, monkeypatch):
    drive = _folder(tmp_path)
    _save(1, "first")
    assert _run("folder", "use", drive, "--encrypt")[0] == 0
    monkeypatch.setenv(PASSPHRASE_ENV_VAR, "left-over-from-another-setup")
    write_files(claude_dir(), {"settings.json": '{"v": 2}'})
    code, text = _run("save", "second")
    assert code == 0, text
    assert _run("restore", "--point", "1", "--dry-run")[0] == 0


@POSIX_ONLY
def test_a_key_file_others_can_read_is_made_owner_only_before_use(tmp_path):
    write_new_key_file(history_key_file())
    os.chmod(history_key_file(), 0o644)
    _save(1, "first")
    code, text = _run("folder", "use", _folder(tmp_path), "--encrypt")
    assert code == 0, text
    assert stat.S_IMODE(os.stat(history_key_file()).st_mode) == 0o600


@POSIX_ONLY
def test_a_key_file_that_cannot_be_made_owner_only_is_refused(tmp_path, monkeypatch):
    write_new_key_file(history_key_file())
    os.chmod(history_key_file(), 0o644)
    _save(1, "first")
    cfg_before = config_file().read_bytes()

    def refuse_change(path, mode):
        raise PermissionError("not allowed")

    monkeypatch.setattr(key_mod, "_change_mode", refuse_change)
    drive = _folder(tmp_path)
    code, text = _run("folder", "use", drive, "--encrypt")
    assert code == 1
    assert text == (
        f"The key file {history_key_file()} can be read by other accounts on this computer and "
        "could not be made owner-only, so it was not used."
    )
    assert config_file().read_bytes() == cfg_before and history_key_file().exists()
