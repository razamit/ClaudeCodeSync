"""What a failed folder switch keeps when its cleanup cannot remove everything.

This computer's id file and the tool's key file are removed again only when
nothing of what the attempt wrote is left in the chosen folder. Otherwise
they stay, so the retry uses the same subfolder (and can open the versions
left there), and the error line names the path of what was left behind. A
subfolder counts as made by this attempt only when its own ``mkdir`` made
it, and a failure after the config was written on a copied computer keeps
the new id the config names.
"""

import json
import os
import shutil
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from claude_cfg import config as cfg_mod
from claude_cfg.cli import app, output
from claude_cfg.paths import (
    CLAUDE_CFG_HOME_ENV,
    CLAUDE_CONFIG_DIR_ENV,
    claude_dir,
    computer_id_file,
    config_file,
    history_key_file,
)
from tests.setup_helpers import set_up_default_history
from tests.sync_helpers import write_files


@pytest.fixture(autouse=True)
def set_up_default_history_here(isolated_home):
    """Every test here starts on a computer set up with the default local
    history, as ``folder use-default`` leaves it: nothing is saved before
    setup (decision row 34)."""
    set_up_default_history()


runner = CliRunner()
needs_posix_modes = pytest.mark.skipif(
    sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="needs POSIX modes and a user other than root",
)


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
    set_up_default_history()  # a computer that saves has been set up (decision row 34)
    write_files(claude_dir(), {"settings.json": json.dumps({"v": value})})
    code, text = _run("save", message)
    assert code == 0, text


def _saved_id():
    return computer_id_file().read_text().strip()


def _local_path():
    return json.loads(config_file().read_text())["local"]["path"]


def _scanned_ids(drive):
    scanned = json.loads(runner.invoke(app, ["folder", "scan", str(drive), "--json"]).output)
    return [found["computer_id"] for found in scanned["histories"]]


def _lock_snapshots_then_refuse_the_config(monkeypatch, drive, locked):
    """The config write fails, and by then no version file can be removed
    (stands in for a file the sync app holds open, or a read-only folder)."""

    def refuse(cfg):
        snapshots = drive / _saved_id() / "snapshots"
        os.chmod(snapshots, 0o500)
        locked.append(snapshots)
        raise OSError("disk full")

    monkeypatch.setattr(cfg_mod, "save", refuse)


@needs_posix_modes
def test_a_version_the_cleanup_cannot_remove_keeps_the_id_so_the_retry_uses_the_same_subfolder(
    tmp_path, monkeypatch
):
    drive = _folder(tmp_path)
    _save(1, "one")
    real_save, locked = cfg_mod.save, []
    _lock_snapshots_then_refuse_the_config(monkeypatch, drive, locked)
    code, text = _run("folder", "use", drive, "--no-encrypt")
    for folder in locked:
        os.chmod(folder, 0o700)
    assert code == 1
    subfolder = drive / _saved_id()
    assert text == (
        f"OSError: disk full Some files this attempt wrote could not be removed and are still in {subfolder}."
    )
    assert computer_id_file().exists() and not history_key_file().exists()
    monkeypatch.setattr(cfg_mod, "save", real_save)
    code, text = _run("folder", "use", drive, "--encrypt")
    assert code == 0, text
    assert [path.name for path in drive.iterdir()] == [subfolder.name]
    assert _local_path() == str(subfolder)
    assert _scanned_ids(drive) == [subfolder.name]


@needs_posix_modes
def test_an_encrypted_version_left_behind_keeps_the_key_file_it_was_written_with(tmp_path, monkeypatch):
    drive = _folder(tmp_path)
    _save(1, "one")
    real_save, locked = cfg_mod.save, []
    _lock_snapshots_then_refuse_the_config(monkeypatch, drive, locked)
    code, text = _run("folder", "use", drive, "--encrypt")
    for folder in locked:
        os.chmod(folder, 0o700)
    assert code == 1
    assert text.endswith(
        f"are still in {drive / _saved_id()}. The key file {history_key_file()} was kept, "
        "because those files are encrypted with it."
    )
    assert computer_id_file().exists() and history_key_file().exists()
    monkeypatch.setattr(cfg_mod, "save", real_save)
    code, text = _run("folder", "use", drive, "--encrypt")
    assert code == 0, text
    assert _run("restore", "--point", "1", "--dry-run")[0] == 0


def test_a_chosen_folder_that_vanished_mid_switch_keeps_the_id_and_the_key_file(tmp_path, monkeypatch):
    drive = _folder(tmp_path)
    away = drive.with_name("drive away")
    _save(1, "one")
    real_save = cfg_mod.save

    def vanish_then_refuse(cfg):
        drive.rename(away)
        raise OSError("disk full")

    monkeypatch.setattr(cfg_mod, "save", vanish_then_refuse)
    code, text = _run("folder", "use", drive, "--encrypt")
    assert code == 1
    first_id = _saved_id()
    assert text == (
        f"OSError: disk full {drive} could not be reached, so files this attempt wrote may still "
        f"be in {drive / first_id}. The key file {history_key_file()} was kept, because those "
        "files are encrypted with it."
    )
    assert history_key_file().exists()
    away.rename(drive)
    monkeypatch.setattr(cfg_mod, "save", real_save)
    code, text = _run("folder", "use", drive, "--encrypt")
    assert code == 0, text
    assert _saved_id() == first_id and [path.name for path in drive.iterdir()] == [first_id]


def test_a_failure_whose_cleanup_removes_everything_still_removes_the_id_and_the_key(tmp_path, monkeypatch):
    drive = _folder(tmp_path)
    _save(1, "one")

    def refuse(cfg):
        raise OSError("disk full")

    monkeypatch.setattr(cfg_mod, "save", refuse)
    code, text = _run("folder", "use", drive, "--encrypt")
    assert code == 1 and text == "OSError: disk full"
    assert list(drive.iterdir()) == []
    assert not computer_id_file().exists() and not history_key_file().exists()


def test_a_file_the_sync_app_adds_keeps_the_subfolder_and_the_id(tmp_path, monkeypatch):
    drive = _folder(tmp_path)
    _save(1, "one")

    def sync_then_refuse(cfg):
        (drive / _saved_id() / ".DS_Store").write_bytes(b"x")
        raise OSError("disk full")

    monkeypatch.setattr(cfg_mod, "save", sync_then_refuse)
    code, text = _run("folder", "use", drive, "--encrypt")
    assert code == 1
    subfolder = drive / _saved_id()
    assert text == f"OSError: disk full The folder this attempt made could not be removed and is still at {subfolder}."
    assert [path.name for path in subfolder.iterdir()] == [".DS_Store"]
    assert computer_id_file().exists() and not history_key_file().exists()


def test_a_subfolder_the_sync_app_brings_down_before_mkdir_is_not_removed(tmp_path, monkeypatch):
    """The sync app creates the subfolder between the check and the mkdir:
    it is not this attempt's, so the cleanup leaves it."""
    drive = _folder(tmp_path)
    _save(1, "one")
    real_mkdir = Path.mkdir

    def sync_app_first(self, *args, **kwargs):
        if self.parent == drive and not self.exists():
            real_mkdir(self)
        return real_mkdir(self, *args, **kwargs)

    def refuse(cfg):
        raise OSError("disk full")

    monkeypatch.setattr(Path, "mkdir", sync_app_first)
    monkeypatch.setattr(cfg_mod, "save", refuse)
    code, _ = _run("folder", "use", drive, "--no-encrypt")
    monkeypatch.setattr(Path, "mkdir", real_mkdir)
    assert code == 1
    assert [path.name for path in drive.iterdir()] == [_saved_id()]
    assert list((drive / _saved_id()).iterdir()) == []


def test_an_interrupt_after_the_config_write_on_a_copied_computer_keeps_the_new_id(
    tmp_path, monkeypatch, fake_machine_identity
):
    root = tmp_path / "computers"

    def use(name):
        monkeypatch.setenv(CLAUDE_CFG_HOME_ENV, str(root / name / "tool"))
        monkeypatch.setenv(CLAUDE_CONFIG_DIR_ENV, str(root / name / "claude"))
        fake_machine_identity.value = f"machine-identifier-of-computer-{name}"

    drive = _folder(tmp_path)
    use("a")
    _save(1, "one")
    assert _run("folder", "use", drive, "--no-encrypt")[0] == 0
    a_id = _saved_id()
    shutil.copytree(root / "a", root / "b")
    use("b")
    original = cfg_mod.save
    armed = {"on": True}

    def save_then_interrupt(cfg):
        original(cfg)
        if armed["on"] and cfg.get("history_folder"):
            armed["on"] = False
            raise KeyboardInterrupt()

    monkeypatch.setattr(cfg_mod, "save", save_then_interrupt)
    runner.invoke(app, ["folder", "use", str(drive), "--no-encrypt"])
    monkeypatch.setattr(cfg_mod, "save", original)
    named = json.loads(config_file().read_text())["history_folder"]["computer_id"]
    assert named != a_id and _saved_id() == named
    status = json.loads(runner.invoke(app, ["folder", "show", "--json"]).output)
    assert status["copied_from_another_computer"] is False
    _save(2, "two")
    assert sorted(_scanned_ids(drive)) == sorted([a_id, named])
    assert len(list((drive / a_id / "snapshots").iterdir())) == 1
