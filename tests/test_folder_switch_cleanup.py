"""A failed folder switch removes exactly what it wrote and nothing else.

The copy reports each version file it uploaded and an ``index.json`` it
created; those are removed, then this computer's subfolder and its
``snapshots/`` folder only when the switch made them and they are empty.
A file the sync app puts there during the switch stays, and an interrupt
after the config was written removes nothing the config names.
"""

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from claude_cfg import config as cfg_mod
from claude_cfg import history_copy
from claude_cfg.cli import app, output
from claude_cfg.computer_id import ComputerIdStore
from claude_cfg.folder_switch_guard import SwitchCleanup
from claude_cfg.history_copy import HistoryCopyManager
from claude_cfg.history_folder_manager import _SwitchPlan
from claude_cfg.history_key_setup import FolderEncryptionChoice, FolderEncryptionMode
from claude_cfg.switch_leftovers import SwitchLeftovers
from claude_cfg.paths import (
    CLAUDE_CFG_HOME_ENV,
    CLAUDE_CONFIG_DIR_ENV,
    claude_dir,
    computer_id_file,
    config_file,
    history_dir,
    history_key_file,
    machine_fingerprint_file,
)
from tests.setup_helpers import set_up_default_history
from tests.sync_helpers import read_tree, write_files


@pytest.fixture(autouse=True)
def set_up_default_history_here(isolated_home):
    """Every test here starts on a computer set up with the default local
    history, as ``folder use-default`` leaves it: nothing is saved before
    setup (decision row 34)."""
    set_up_default_history()


runner = CliRunner()
MACHINES = {"a": "machine-identifier-of-computer-a", "b": "machine-identifier-of-computer-b"}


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
    assert _run("save", message)[0] == 0


def _saved_id():
    return computer_id_file().read_text().strip()


def _local_path():
    return json.loads(config_file().read_text())["local"]["path"]


def _cut_newest_short(history: Path) -> bytes:
    newest = sorted((history / "snapshots").iterdir())[-1]
    whole = newest.read_bytes()
    newest.write_bytes(whole[:40])
    return whole


def _restore_newest(history: Path, whole: bytes) -> None:
    sorted((history / "snapshots").iterdir())[-1].write_bytes(whole)


def test_a_retry_after_repair_works_on_a_computer_that_already_has_an_id(tmp_path):
    first, second = _folder(tmp_path, "first"), _folder(tmp_path, "second")
    _save(1, "one")
    assert _run("folder", "use", first, "--no-encrypt")[0] == 0
    assert _run("folder", "use-default")[0] == 0
    _save(2, "two")
    whole = _cut_newest_short(history_dir())
    code, _ = _run("folder", "use", second, "--encrypt")
    assert code == 1
    assert list(second.iterdir()) == [] and not history_key_file().exists()
    _restore_newest(history_dir(), whole)
    code, text = _run("folder", "use", second, "--encrypt")
    assert code == 0, text
    assert "Copied 2 version(s)." in text
    assert _local_path() == str(second / _saved_id())


def test_a_failed_first_switch_leaves_nothing_in_the_folder(tmp_path):
    drive = _folder(tmp_path)
    _save(1, "one")
    _save(2, "two")
    _cut_newest_short(history_dir())
    before = read_tree(history_dir())
    code, _ = _run("folder", "use", drive, "--encrypt")
    assert code == 1
    assert list(drive.iterdir()) == []
    assert not computer_id_file().exists() and not history_key_file().exists()
    assert read_tree(history_dir()) == before


def test_a_file_the_sync_app_adds_during_the_switch_survives_the_cleanup(tmp_path, monkeypatch):
    drive = _folder(tmp_path)
    _save(1, "one")
    _save(2, "two")
    ComputerIdStore(computer_id_file()).load_or_create()
    real_copy_one = HistoryCopyManager._copy_one
    calls = []

    def copy_then_sync_then_stop(self, entry):
        calls.append(entry.snapshot_id)
        if len(calls) == 2:
            synced = drive / _saved_id() / "snapshots" / "009_20261101T000000_from-the-cloud_abcdef.zip"
            synced.write_bytes(b"a version the sync app brought down")
            raise RuntimeError("the computer went to sleep")
        return real_copy_one(self, entry)

    monkeypatch.setattr(history_copy.HistoryCopyManager, "_copy_one", copy_then_sync_then_stop)
    code, _ = _run("folder", "use", drive, "--no-encrypt")
    assert code == 1
    subfolder = drive / _saved_id()
    assert sorted(path.name for path in (subfolder / "snapshots").iterdir()) == [
        "009_20261101T000000_from-the-cloud_abcdef.zip"
    ]
    assert _local_path() == str(history_dir())


def test_an_index_this_switch_created_is_removed_and_one_that_was_there_stays(tmp_path, monkeypatch):
    drive = _folder(tmp_path)
    _save(1, "one")
    assert _run("folder", "use", drive, "--no-encrypt")[0] == 0
    assert _run("folder", "use-default")[0] == 0
    _save(2, "two")
    subfolder = drive / _saved_id()
    assert (subfolder / "index.json").exists()

    def refuse_config_write(cfg):
        raise OSError("disk full")

    monkeypatch.setattr(cfg_mod, "save", refuse_config_write)
    code, _ = _run("folder", "use", drive, "--no-encrypt")
    assert code == 1
    assert sorted(path.name for path in (subfolder / "snapshots").iterdir()) == [
        sorted((history_dir() / "snapshots").iterdir())[0].name
    ]
    assert json.loads((subfolder / "index.json").read_text())["snapshots"]


def test_an_index_a_failed_first_switch_wrote_is_removed_with_its_versions(tmp_path, monkeypatch):
    drive = _folder(tmp_path)
    _save(1, "one")

    def refuse_config_write(cfg):
        raise OSError("disk full")

    monkeypatch.setattr(cfg_mod, "save", refuse_config_write)
    code, _ = _run("folder", "use", drive, "--no-encrypt")
    assert code == 1
    assert list(drive.iterdir()) == [] and not computer_id_file().exists()


def test_an_interrupt_right_after_the_config_write_removes_nothing_it_names(tmp_path, monkeypatch):
    _save(1, "first")
    drive = _folder(tmp_path)
    original = cfg_mod.save
    armed = {"on": True}

    def save_then_interrupt(cfg):
        original(cfg)
        if armed["on"] and cfg.get("history_folder"):
            armed["on"] = False
            raise KeyboardInterrupt()

    monkeypatch.setattr(cfg_mod, "save", save_then_interrupt)
    runner.invoke(app, ["folder", "use", str(drive), "--encrypt"])
    config = json.loads(config_file().read_text())
    assert config["local"]["path"] == str(drive / _saved_id())
    assert history_key_file().exists() and computer_id_file().exists()
    assert len(list((drive / _saved_id() / "snapshots").iterdir())) == 1
    monkeypatch.setattr(cfg_mod, "save", original)
    write_files(claude_dir(), {"settings.json": json.dumps({"v": 2})})
    code, text = _run("save", "after")
    assert code == 0, text


def test_folders_are_removed_only_when_new_and_empty_and_never_recursively(tmp_path):
    existing, made, kept_busy = tmp_path / "existing", tmp_path / "made", tmp_path / "busy"
    existing.mkdir()
    cleanup = SwitchCleanup(lambda: {})
    for folder in (existing, made, kept_busy):
        cleanup.created.watch_folder(folder)
    made.mkdir(), kept_busy.mkdir()
    (kept_busy / "from-the-sync-app.zip").write_bytes(b"x")
    written = made / "ours.zip"
    written.write_bytes(b"y")
    cleanup.created.written(written)
    cleanup.after_failure()
    assert existing.is_dir() and not made.exists()
    assert (kept_busy / "from-the-sync-app.zip").exists()


def test_a_config_that_cannot_be_read_after_the_write_started_keeps_everything(tmp_path):
    def unreadable():
        raise ValueError("cut short")

    cleanup = SwitchCleanup(unreadable)
    made = tmp_path / "id"
    cleanup.created.watch(made)
    made.write_text("new id")
    cleanup.writing_config({"local": {"path": "x"}})
    cleanup.after_failure()
    assert made.exists()


def test_a_switch_plan_never_shows_the_config_in_its_repr(tmp_path):
    current = {"encryption": {"passphrase": "pw-only-here"}}
    cleanup = SwitchCleanup(dict)
    choice = FolderEncryptionChoice(FolderEncryptionMode.PLAIN)
    plan = _SwitchPlan(current, tmp_path, choice, cleanup, SwitchLeftovers(cleanup.created))
    assert "pw-only-here" not in repr(plan)


class _Computers:
    def __init__(self, root: Path, monkeypatch, identity) -> None:
        self.root, self._monkeypatch, self._identity = root, monkeypatch, identity

    def use(self, name: str) -> None:
        self._monkeypatch.setenv(CLAUDE_CFG_HOME_ENV, str(self.root / name / "tool"))
        self._monkeypatch.setenv(CLAUDE_CONFIG_DIR_ENV, str(self.root / name / "claude"))
        self._identity.value = MACHINES[name]

    def copy(self, source: str, target: str) -> None:
        shutil.copytree(self.root / source, self.root / target)


def test_a_failed_folder_use_on_a_copied_computer_leaves_no_orphan_subfolder(
    tmp_path, monkeypatch, fake_machine_identity
):
    computers = _Computers(tmp_path / "computers", monkeypatch, fake_machine_identity)
    drive = _folder(tmp_path)
    computers.use("a")
    _save(1, "one")
    assert _run("folder", "use", drive, "--no-encrypt")[0] == 0
    _save(2, "two")
    a_subfolder = drive / _saved_id()
    computers.copy("a", "b")
    computers.use("b")
    _cut_newest_short(a_subfolder)
    a_tree, kept_fingerprint = read_tree(a_subfolder), machine_fingerprint_file().read_text()
    config_before = config_file().read_bytes()
    for _ in range(2):
        code, _ = _run("folder", "use", drive, "--no-encrypt")
        assert code == 1
    assert [path.name for path in drive.iterdir()] == [a_subfolder.name]
    assert read_tree(a_subfolder) == a_tree
    assert _saved_id() == a_subfolder.name
    assert machine_fingerprint_file().read_text() == kept_fingerprint
    assert config_file().read_bytes() == config_before
    scanned = json.loads(runner.invoke(app, ["folder", "scan", str(drive), "--json"]).output)
    assert [found["computer_id"] for found in scanned["histories"]] == [a_subfolder.name]
