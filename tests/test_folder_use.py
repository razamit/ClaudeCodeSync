"""(a), (c), (d): showing the setup, starting to use a chosen folder, going back
to the default folder, and the key file that encrypts a folder."""

import json
import os
import stat
import sys

import pytest
from typer.testing import CliRunner

from claude_cfg import config as cfg_mod
from claude_cfg import history_key_file as key_mod
from claude_cfg.cli import app, output
from claude_cfg.encryption import is_encrypted
from claude_cfg.history_key_file import read_key, write_new_key_file
from claude_cfg.passphrase_verifier import create_verifier
from claude_cfg.program_name import PROGRAM_NAME_ENV
from claude_cfg.paths import (
    claude_dir,
    computer_id_file,
    config_file,
    history_dir,
    history_key_file,
    state_file,
)
from claude_cfg.sync_state import SyncStateStore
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
    monkeypatch.setattr(output.console, "width", 300)


@pytest.fixture
def drive(tmp_path):
    folder = tmp_path / "My Drive" / "Backups"
    folder.mkdir(parents=True)
    return folder


def _invoke(*arguments):
    return runner.invoke(app, [str(a) for a in arguments])


def _two_local_versions() -> None:
    write_files(claude_dir(), {"settings.json": '{"v": 1}', "CLAUDE.md": "# one"})
    assert _invoke("save", "first").exit_code == 0
    write_files(claude_dir(), {"settings.json": '{"v": 2}'})
    assert _invoke("save", "second").exit_code == 0


def _computer_folder(drive):
    return drive / computer_id_file().read_text().strip()


def test_use_requires_one_encryption_answer(isolated_home, drive):
    for arguments in ([], ["--encrypt", "--no-encrypt"], ["--no-encrypt", "--key-file", "/x.key"]):
        result = _invoke("folder", "use", drive, *arguments)
        assert result.exit_code == 2, result.output
    assert list(drive.iterdir()) == []


def test_use_copies_versions_and_switches_without_encryption(isolated_home, drive):
    _two_local_versions()
    old = read_tree(history_dir())
    result = _invoke("folder", "use", drive, "--no-encrypt")
    assert result.exit_code == 0, result.output
    target = _computer_folder(drive)
    assert [p.name for p in drive.iterdir()] == [target.name]
    for name, content in old.items():
        if name.startswith("snapshots/"):
            assert (target / name).read_bytes() == content
    assert read_tree(history_dir()) == old  # the old history stays
    cfg = json.loads(config_file().read_text())
    assert cfg["local"] == {"path": str(target), "create_missing": False}
    assert cfg["history_folder"] == {"path": str(drive), "computer_id": target.name}
    assert cfg["automatic_default"] is True and cfg["autosave"]["enabled"] is True
    assert cfg["encryption"] == {"enabled": False}
    state = SyncStateStore(state_file()).load()
    assert (target / state.snapshot_key).is_file()
    text = " ".join(result.output.split())
    assert "Copied 2 version(s)." in text and str(history_dir()) in text
    assert "Automatic saving is on." in text


def test_running_use_again_changes_nothing(isolated_home, drive):
    _two_local_versions()
    assert _invoke("folder", "use", drive, "--no-encrypt").exit_code == 0
    before, cfg_before = read_tree(drive), config_file().read_bytes()
    result = _invoke("folder", "use", str(drive) + "/", "--no-encrypt")
    assert result.exit_code == 0
    assert "Nothing was changed" in result.output
    assert read_tree(drive) == before and config_file().read_bytes() == cfg_before


def test_missing_folder_is_an_error_and_nothing_changes(isolated_home, tmp_path):
    _two_local_versions()
    cfg_before = config_file().read_bytes()
    missing = tmp_path / "GoogleDrive-me@example.com" / "My Drive"
    result = _invoke("folder", "use", missing, "--no-encrypt")
    assert result.exit_code == 1
    assert "does not exist" in result.output
    assert not missing.exists() and not missing.parent.exists()
    assert config_file().read_bytes() == cfg_before


def test_use_with_encryption_makes_a_private_key_and_encrypted_copies(isolated_home, drive):
    _two_local_versions()
    result = _invoke("folder", "use", drive, "--encrypt")
    assert result.exit_code == 0, result.output
    key_text = read_key(history_key_file())
    target = _computer_folder(drive)
    copies = sorted((target / "snapshots").iterdir())
    assert len(copies) == 2 and all(p.name.endswith(".zip.enc") for p in copies)
    assert all(is_encrypted(p.read_bytes()) for p in copies)
    cfg = json.loads(config_file().read_text())
    assert cfg["encryption"]["enabled"] is True
    assert cfg["encryption"]["key_file"] == str(history_key_file())
    assert "passphrase_verifier" in cfg["encryption"] and "passphrase" not in cfg["encryption"]
    assert key_text not in result.output
    assert all(key_text.encode() not in p.read_bytes() for p in drive.rglob("*") if p.is_file())
    assert str(history_key_file()) in " ".join(result.output.split())
    assert "password manager" in result.output


@POSIX_ONLY
def test_key_file_is_owner_only(isolated_home, drive):
    _two_local_versions()
    assert _invoke("folder", "use", drive, "--encrypt").exit_code == 0
    assert stat.S_IMODE(os.stat(history_key_file()).st_mode) == 0o600


@POSIX_ONLY
def test_key_file_that_cannot_be_private_leaves_everything_as_it_was(isolated_home, drive, monkeypatch):
    _two_local_versions()
    cfg_before = config_file().read_bytes()
    monkeypatch.setattr(key_mod, "_permission_bits", lambda path: 0o644)
    result = _invoke("folder", "use", drive, "--encrypt")
    assert result.exit_code == 1
    assert "owner-only" in result.output
    assert config_file().read_bytes() == cfg_before
    assert list(drive.iterdir()) == [] and not history_key_file().exists()


def test_save_after_use_goes_to_the_subfolder_encrypted(isolated_home, drive):
    _two_local_versions()
    assert _invoke("folder", "use", drive, "--encrypt").exit_code == 0
    write_files(claude_dir(), {"settings.json": '{"v": 3}'})
    result = _invoke("save", "third")
    assert result.exit_code == 0, result.output
    names = sorted(p.name for p in (_computer_folder(drive) / "snapshots").iterdir())
    assert len(names) == 3 and names[-1].startswith("003_") and names[-1].endswith(".zip.enc")
    assert len(list((history_dir() / "snapshots").iterdir())) == 2


def test_key_file_from_another_computer_is_installed(isolated_home, drive, tmp_path):
    copy = tmp_path / "usb" / "laptop.key"
    write_new_key_file(copy)
    _two_local_versions()
    result = _invoke("folder", "use", drive, "--key-file", copy)
    assert result.exit_code == 0, result.output
    assert read_key(history_key_file()) == read_key(copy)
    text = " ".join(result.output.split())
    assert f"the key from {copy}" in text and "new key file" not in text


def test_key_file_inside_the_chosen_folder_is_refused(isolated_home, drive):
    inside = drive / "laptop.key"
    write_new_key_file(inside)
    _two_local_versions()
    result = _invoke("folder", "use", drive, "--key-file", inside)
    assert result.exit_code == 1
    assert "synced next to the versions" in " ".join(result.output.split())
    assert not history_key_file().exists() and [p.name for p in drive.iterdir()] == ["laptop.key"]


def test_a_different_key_already_set_up_is_refused(isolated_home, drive, tmp_path):
    write_new_key_file(history_key_file())
    copy = tmp_path / "other.key"
    write_new_key_file(copy)
    _two_local_versions()
    result = _invoke("folder", "use", drive, "--key-file", copy)
    assert result.exit_code == 1 and "different key file" in result.output
    assert list(drive.iterdir()) == []


def test_use_default_copies_back_and_decrypts(isolated_home, drive):
    _two_local_versions()
    assert _invoke("folder", "use", drive, "--encrypt").exit_code == 0
    write_files(claude_dir(), {"settings.json": '{"v": 3}'})
    assert _invoke("save", "third").exit_code == 0
    result = _invoke("folder", "use-default")
    assert result.exit_code == 0, result.output
    names = sorted(p.name for p in (history_dir() / "snapshots").iterdir())
    assert len(names) == 3 and all(name.endswith(".zip") for name in names)
    cfg = json.loads(config_file().read_text())
    assert cfg["local"] == {"path": str(history_dir())} and "history_folder" not in cfg
    assert cfg["encryption"] == {"enabled": False}
    assert "Nothing was changed" in _invoke("folder", "use-default").output
    assert _invoke("restore", "--point", "3", "--dry-run").exit_code == 0


def test_init_backend_needs_replace_backend(isolated_home, drive, tmp_path):
    june = tmp_path / "june"
    cfg_mod.save({
        "storage": "local", "local": {"path": str(june)}, "tracked": ["settings.json"],
        "encryption": {"enabled": True, "passphrase": "backend-pw", "passphrase_verifier": create_verifier("backend-pw")},
    })
    _two_local_versions()
    backend_before = read_tree(june)
    assert len([name for name in backend_before if name.startswith("snapshots/")]) == 2
    result = _invoke("folder", "use", drive, "--no-encrypt")
    assert result.exit_code == 1 and "--replace-backend" in result.output
    assert list(drive.iterdir()) == []
    result = _invoke("folder", "use", drive, "--no-encrypt", "--replace-backend")
    assert result.exit_code == 0, result.output
    cfg = json.loads(config_file().read_text())
    assert cfg["automatic_default"] is True and cfg["tracked"] == ["settings.json"]
    assert cfg["autosave"]["enabled"] is True
    assert cfg["encryption"] == {"enabled": False}
    text = " ".join(result.output.split())
    assert "Replaced the backend set up with `claude-cfg init` (storage: local)." in text
    assert "Nothing was copied: the versions on that backend stay where they are." in text
    assert "backend-pw" not in text
    assert read_tree(june) == backend_before
    assert list((_computer_folder(drive)).iterdir()) == []
    assert SyncStateStore(state_file()).load() is None


def test_the_saved_state_follows_the_copy_into_an_encrypted_folder(isolated_home, drive):
    _two_local_versions()
    local_key = SyncStateStore(state_file()).load().snapshot_key
    assert local_key.endswith(".zip")
    assert _invoke("folder", "use", drive, "--encrypt").exit_code == 0
    state = SyncStateStore(state_file()).load()
    assert state.snapshot_key == local_key + ".enc"
    assert (_computer_folder(drive) / state.snapshot_key).is_file()
    write_files(claude_dir(), {"settings.json": '{"v": 3}'})
    status = _invoke("status")
    assert status.exit_code == 0, status.output


def test_show_reports_the_setup_without_changing_anything(isolated_home, drive):
    before = config_file().read_bytes()
    result = _invoke("folder", "show", "--json")
    assert result.exit_code == 0 and config_file().read_bytes() == before
    assert json.loads(result.output)["setup"] == "default"
    _two_local_versions()
    assert _invoke("folder", "use", drive, "--encrypt").exit_code == 0
    document = json.loads(_invoke("folder", "show", "--json").output)
    assert document["setup"] == "folder" and document["history_folder"] == str(drive)
    assert document["computer_id"] == _computer_folder(drive).name
    assert document["encrypted"] is True and document["key_file"] == str(history_key_file())
    assert document["versions"] == 2 and document["available"] is True
    text = _invoke("folder", "show").output
    assert read_key(history_key_file()) not in text
    assert "Versions: 2 versions" in text


def test_messages_under_the_plugin_name_point_to_the_setup_skill(isolated_home, drive, monkeypatch):
    monkeypatch.setenv(PROGRAM_NAME_ENV, "config-history")
    _two_local_versions()
    result = _invoke("folder", "use", drive, "--encrypt")
    assert result.exit_code == 0, result.output
    text = " ".join(result.output.split())
    assert "/config-history:setup" in text
    assert "claude-cfg folder" not in text and "config-history folder" not in text
