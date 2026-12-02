"""A tool folder copied to another computer never saves into the first
computer's subfolder of a chosen history folder.

Two computers are two tool folders and two Claude folders, set with
``CLAUDE_CFG_HOME`` and ``CLAUDE_CONFIG_DIR``, each with its own fake
machine identifier. Computer B starts as a copy of computer A, the way
Migration Assistant, a backup restore or a disk clone leaves it.
"""

import json
import shutil
import zipfile
from pathlib import Path

import pytest
from typer.testing import CliRunner

from claude_cfg.autosave_manager import AutoSaveOutcome
from claude_cfg.autosave_setup import build_autosave_manager
from claude_cfg.cli import app, output
from claude_cfg.copied_settings_message import COPIED_SETTINGS_TEXT, copied_settings_text
from claude_cfg.machine_fingerprint import fingerprint_of
from claude_cfg.paths import (
    CLAUDE_CFG_HOME_ENV,
    CLAUDE_CONFIG_DIR_ENV,
    claude_dir,
    computer_id_file,
    config_file,
    history_dir,
    machine_fingerprint_file,
)
from claude_cfg.program_name import PROGRAM_NAME_ENV
from tests.setup_helpers import set_up_default_history
from tests.sync_helpers import read_tree, write_files

runner = CliRunner()
MACHINES = {"a": "machine-identifier-of-computer-a", "b": "machine-identifier-of-computer-b"}


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 400)


class Computers:
    """Switches the tool folder, the Claude folder and the machine identifier."""

    def __init__(self, root: Path, monkeypatch, fake_machine_identity) -> None:
        self.root = root
        self._monkeypatch = monkeypatch
        self._identity = fake_machine_identity

    def use(self, name: str) -> None:
        """Switch to computer ``name``. Every computer here has been set up
        (decision row 34): one with no config yet gets the default local
        history, as ``folder use-default`` leaves it."""
        self._monkeypatch.setenv(CLAUDE_CFG_HOME_ENV, str(self.root / name / "tool"))
        self._monkeypatch.setenv(CLAUDE_CONFIG_DIR_ENV, str(self.root / name / "claude"))
        self._identity.value = MACHINES[name]
        set_up_default_history()

    def copy(self, source: str, target: str) -> None:
        shutil.copytree(self.root / source, self.root / target)


@pytest.fixture
def computers(tmp_path, monkeypatch, fake_machine_identity):
    return Computers(tmp_path / "computers", monkeypatch, fake_machine_identity)


@pytest.fixture
def drive(tmp_path):
    folder = tmp_path / "Google Drive" / "Claude"
    folder.mkdir(parents=True)
    return folder


def run(*arguments):
    result = runner.invoke(app, [str(argument) for argument in arguments])
    return result.exit_code, " ".join(result.output.split())


def _saved_id() -> str:
    return computer_id_file().read_text().strip()


def _change_settings(text: str) -> None:
    write_files(claude_dir(), {"settings.json": json.dumps({"value": text})})


@pytest.fixture
def copied(computers, drive):
    """A saves to its subfolder of the drive; B is a copy of A's folders."""
    computers.use("a")
    _change_settings("a-1")
    assert run("save", "first on a")[0] == 0
    assert run("folder", "use", drive, "--no-encrypt")[0] == 0
    computers.copy("a", "b")
    computers.use("b")
    _change_settings("b-1")
    return drive / _saved_id()


def test_first_run_keeps_the_fingerprint_of_this_machine(computers):
    computers.use("a")
    _change_settings("a-1")
    assert not machine_fingerprint_file().exists()
    assert run("save", "first")[0] == 0
    kept = machine_fingerprint_file().read_text()
    assert kept.strip() == fingerprint_of(MACHINES["a"])
    assert MACHINES["a"] not in kept


def test_an_install_from_before_the_check_keeps_one_and_saves(copied, computers):
    computers.use("a")
    machine_fingerprint_file().unlink()
    before = len(read_tree(copied))
    assert run("save", "after the upgrade")[0] == 0
    assert machine_fingerprint_file().read_text().strip() == fingerprint_of(MACHINES["a"])
    assert len(read_tree(copied)) > before


def test_the_same_machine_saves_as_usual(copied, computers):
    computers.use("a")
    _change_settings("a-2")
    before = read_tree(copied)
    message = json.loads(runner.invoke(app, ["session-hook", "start"]).output)["systemMessage"]
    assert "saved version 2" in message and COPIED_SETTINGS_TEXT not in message
    assert read_tree(copied) != before
    _change_settings("a-3")
    code, text = run("save", "by hand")
    assert code == 0 and "copied from another computer" not in text
    assert len(list((copied / "snapshots").iterdir())) == 3
    assert machine_fingerprint_file().read_text().strip() == fingerprint_of(MACHINES["a"])


def test_a_manual_save_on_the_copy_writes_nothing(copied, drive):
    before = read_tree(drive)
    code, text = run("save", "on b")
    assert code == 1
    assert text == copied_settings_text()
    assert read_tree(drive) == before


def test_auto_save_on_the_copy_writes_nothing_and_prunes_nothing(computers, drive):
    computers.use("a")
    _change_settings("a-1")
    assert run("folder", "use", drive, "--no-encrypt")[0] == 0
    for number in range(2, 5):
        _change_settings(f"a-{number}")
        assert run("autosave")[0] == 0
    subfolder = drive / _saved_id()
    assert len(list((subfolder / "snapshots").iterdir())) == 3
    computers.copy("a", "b")
    computers.use("b")
    assert run("config", "autosave", "--keep", "1")[0] == 0
    _change_settings("b-1")
    before = read_tree(drive)
    code, text = run("autosave")
    assert code == 1 and text == copied_settings_text()
    result = build_autosave_manager(set_up_default_history()).run()
    assert result.outcome is AutoSaveOutcome.SETTINGS_COPIED and result.pruned_count == 0
    assert read_tree(drive) == before


def test_the_start_notice_says_it_once_a_day_in_one_line(copied, drive):
    before = read_tree(drive)
    message = json.loads(runner.invoke(app, ["session-hook", "start"]).output)["systemMessage"]
    assert len(message.splitlines()) == 1
    assert message == f"claude-cfg: {copied_settings_text()}"
    assert "claude-cfg folder use <folder>" in message
    assert runner.invoke(app, ["session-hook", "start"]).output == ""
    end = runner.invoke(app, ["session-hook", "end"])
    assert end.exit_code == 0 and end.output == ""
    assert read_tree(drive) == before


def test_the_start_notice_also_shows_with_auto_save_off(copied, drive):
    assert run("config", "autosave", "--disable")[0] == 0
    before = read_tree(drive)
    message = json.loads(runner.invoke(app, ["session-hook", "start"]).output)["systemMessage"]
    assert COPIED_SETTINGS_TEXT in message
    assert read_tree(drive) == before


def test_the_start_notice_names_the_setup_skill_inside_the_plugin(copied, monkeypatch):
    monkeypatch.setenv(PROGRAM_NAME_ENV, "config-history")
    message = json.loads(runner.invoke(app, ["session-hook", "start"]).output)["systemMessage"]
    assert message.startswith("config-history: ")
    assert COPIED_SETTINGS_TEXT in message and "/config-history:setup" in message
    assert "claude-cfg" not in message and "folder use" not in message


def _assert_new_subfolder(drive, old_subfolder, old_tree):
    new_id = _saved_id()
    assert new_id != old_subfolder.name
    assert sorted(path.name for path in drive.iterdir()) == sorted([old_subfolder.name, new_id])
    assert read_tree(old_subfolder) == old_tree
    assert json.loads(config_file().read_text())["history_folder"]["computer_id"] == new_id
    assert machine_fingerprint_file().read_text().strip() == fingerprint_of(MACHINES["b"])
    return drive / new_id


def test_folder_use_on_the_copy_starts_its_own_subfolder(copied, drive, computers):
    old_tree = read_tree(copied)
    code, text = run("folder", "use", drive, "--no-encrypt")
    assert code == 0, text
    assert "Copied 1 version(s)." in text
    new_subfolder = _assert_new_subfolder(drive, copied, old_tree)
    assert run("save", "b's own")[0] == 0
    assert len(list((new_subfolder / "snapshots").iterdir())) == 2
    assert read_tree(copied) == old_tree
    computers.use("a")
    _change_settings("a-2")
    assert run("save", "a again")[0] == 0
    assert len(list((copied / "snapshots").iterdir())) == 2


def test_folder_use_on_the_copy_with_encryption(computers, drive):
    computers.use("a")
    _change_settings("a-1")
    assert run("save", "first")[0] == 0
    assert run("folder", "use", drive, "--encrypt")[0] == 0
    old_subfolder = drive / _saved_id()
    computers.copy("a", "b")
    computers.use("b")
    old_tree = read_tree(old_subfolder)
    code, text = run("folder", "use", drive, "--encrypt")
    assert code == 0, text
    _assert_new_subfolder(drive, old_subfolder, old_tree)
    _change_settings("b-1")
    assert run("save", "b's own")[0] == 0
    assert read_tree(old_subfolder) == old_tree


def test_a_folder_use_that_fails_on_the_copy_keeps_saving_refused(copied, drive, tmp_path):
    old_id, kept = _saved_id(), machine_fingerprint_file().read_text()
    before = read_tree(drive)
    code, _ = run("folder", "use", drive, "--key-file", tmp_path / "no-such.key")
    assert code == 1
    assert _saved_id() == old_id and machine_fingerprint_file().read_text() == kept
    assert run("save", "on b")[0] == 1
    assert read_tree(drive) == before and [path.name for path in drive.iterdir()] == [old_id]


def test_folder_use_default_on_the_copy_gives_a_new_id(copied, drive):
    old_id, old_tree = _saved_id(), read_tree(copied)
    code, text = run("folder", "use-default")
    assert code == 0, text
    assert _saved_id() != old_id
    assert machine_fingerprint_file().read_text().strip() == fingerprint_of(MACHINES["b"])
    assert run("save", "b in the default folder")[0] == 0
    assert len(list((history_dir() / "snapshots").iterdir())) == 2
    assert read_tree(copied) == old_tree


def test_an_unreadable_machine_identifier_skips_the_check(copied, fake_machine_identity):
    fake_machine_identity.value = None
    kept = machine_fingerprint_file().read_text()
    assert run("save", "on b")[0] == 0
    assert machine_fingerprint_file().read_text() == kept


def test_a_copy_in_the_default_folder_saves_and_keeps_the_old_fingerprint(computers, drive):
    computers.use("a")
    _change_settings("a-1")
    assert run("folder", "use", drive, "--no-encrypt")[0] == 0
    a_subfolder = drive / _saved_id()
    assert run("folder", "use-default")[0] == 0
    computers.copy("a", "b")
    computers.use("b")
    _change_settings("b-1")
    assert run("save", "b in the default folder")[0] == 0
    assert machine_fingerprint_file().read_text().strip() == fingerprint_of(MACHINES["a"])
    a_tree = read_tree(a_subfolder)
    assert run("folder", "use", drive, "--no-encrypt")[0] == 0
    assert _saved_id() != a_subfolder.name
    assert read_tree(a_subfolder) == a_tree


def test_folder_show_says_the_settings_were_copied(copied, computers):
    shown = json.loads(runner.invoke(app, ["folder", "show", "--json"]).output)
    assert shown["copied_from_another_computer"] is True
    code, text = run("folder", "show")
    assert code == 0 and "were copied from another computer" in text
    computers.use("a")
    shown = json.loads(runner.invoke(app, ["folder", "show", "--json"]).output)
    assert shown["copied_from_another_computer"] is False
    assert "copied from another computer" not in run("folder", "show")[1]


@pytest.mark.parametrize(
    "arguments",
    [["history"], ["status"], ["diff"], ["restore", "--dry-run"], ["folder", "scan", "DRIVE"]],
)
def test_reading_commands_keep_working_on_the_copy(copied, drive, arguments):
    before = read_tree(drive)
    assert run("save", "refused")[0] == 1
    code, text = run(*[str(drive) if argument == "DRIVE" else argument for argument in arguments])
    assert code == 0, text
    assert read_tree(drive) == before


def _all_bytes_under(folder: Path) -> list:
    found = []
    for path in folder.rglob("*"):
        if path.is_file():
            found.append(path.read_bytes())
            if zipfile.is_zipfile(path):
                with zipfile.ZipFile(path) as archive:
                    found.extend(archive.read(name) for name in archive.namelist())
    return found


def test_the_identifier_and_its_hash_are_never_shown_or_saved(computers, drive, monkeypatch):
    computers.use("a")
    _change_settings("a-1")
    outputs = [run("save", "first")[1], run("folder", "use", drive, "--no-encrypt")[1]]
    computers.copy("a", "b")
    computers.use("b")
    _change_settings("b-1")
    for arguments in (["save"], ["autosave"], ["session-hook", "start"], ["folder", "show"],
                      ["folder", "show", "--json"], ["folder", "use", drive, "--no-encrypt"],
                      ["save", "b's own"], ["folder", "show", "--json"], ["status"]):
        outputs.append(run(*arguments)[1])
    assert outputs[2] == copied_settings_text()
    assert machine_fingerprint_file().read_text().strip() == fingerprint_of(MACHINES["b"])
    secrets = [MACHINES["a"], MACHINES["b"], fingerprint_of(MACHINES["a"]), fingerprint_of(MACHINES["b"])]
    secrets += [secret.split(":", 1)[-1] for secret in secrets]
    for secret in secrets:
        assert not any(secret in text for text in outputs)
        assert not any(secret.encode() in content for content in _all_bytes_under(drive))
