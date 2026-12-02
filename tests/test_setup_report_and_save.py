"""The setup report, the save at setup after it, and what a failure leaves.

Decision row 38 point 3: the switch report is printed before the save at
setup starts, so an interrupted save still leaves the user with where the
earlier versions went and where a new key file is. The save never raises a
failure, but an interrupt is passed on. A setup that fails after its config
was written went through, so the earlier versions are not put back then.
"""

import pytest

from claude_cfg import config as cfg_mod
from claude_cfg.autosave_manager import AutoSaveActions, AutoSaveManager, ChangeReport
from claude_cfg.autosave_message import FULL_COPY_MESSAGE
from claude_cfg.cli import folder_commands, output
from claude_cfg.cli.folder_output import setup_save_line
from claude_cfg.exclusive_lock import ExclusiveFileLock
from claude_cfg.folder_switch_result import FolderSwitchResult
from claude_cfg.paths import claude_dir, config_dir, config_file, history_dir, history_key_file
from claude_cfg.save_at_setup import SaveAtSetup
from tests.earlier_versions_helpers import PLAIN, contents, invoke, leave_versions
from tests.sync_helpers import write_files


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 400)


@pytest.fixture(autouse=True)
def some_settings(isolated_home):
    write_files(claude_dir(), {"settings.json": '{"model": "opus"}'})


@pytest.fixture
def drive(tmp_path):
    folder = tmp_path / "My Drive" / "Backups"
    folder.mkdir(parents=True)
    return folder


def _moved_folders():
    return sorted(config_dir().glob("history-earlier-*"))


class _InterruptedSave:
    def run(self):
        raise KeyboardInterrupt


def test_an_interrupted_save_at_setup_leaves_the_report_printed(monkeypatch, drive):
    leave_versions(PLAIN, ["folder", "use-default"], history_dir(), monkeypatch)
    monkeypatch.setattr(folder_commands, "build_autosave_manager", lambda cfg: _InterruptedSave())
    code, text = invoke("folder", "use", drive, "--encrypt")
    assert code != 0, text
    [moved] = _moved_folders()
    lines = text.splitlines()
    assert lines[0].startswith("History folder set: ")
    assert f"  Moved the 2 earlier version(s) on this computer to {moved}. They can still be restored from there." in lines
    assert f"  Encrypted with a new key file: {history_key_file()}" in lines
    assert "  Automatic saving is on." in lines
    assert "Saved version" not in text and "could not be saved" not in text
    assert config_file().is_file() and history_key_file().is_file()


def test_the_save_at_setup_passes_an_interrupt_on():
    switched = FolderSwitchResult(history_path=history_dir(), unchanged=False, encrypted=False, autosave_on=True)

    def interrupted(cfg):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        SaveAtSetup(dict, interrupted, lambda cfg: 0).save_after(switched)


@pytest.mark.parametrize("command", [["use-default"], ["use", "<drive>", "--no-encrypt"]])
def test_a_setup_that_fails_after_writing_its_config_leaves_the_earlier_versions_moved(monkeypatch, drive, command):
    left = leave_versions(PLAIN, ["folder", "use-default"], history_dir(), monkeypatch)
    write_config = cfg_mod.save

    def written_then_failed(cfg):
        write_config(cfg)
        raise OSError("failed after the config was written")

    monkeypatch.setattr(cfg_mod, "save", written_then_failed)
    code, text = invoke("folder", *[drive if word == "<drive>" else word for word in command])
    assert code == 1
    [moved] = _moved_folders()
    assert f"The earlier versions are in {moved}." in " ".join(text.split())
    assert contents(moved) == left and config_file().is_file()


def test_when_the_history_cannot_be_listed_the_save_is_called_a_full_copy(tmp_path):
    """A first save over a history that may hold versions: "a full copy of
    your settings" is true either way, "the first version" may not be."""
    messages = []

    def unlistable():
        raise OSError("cannot list the history")

    actions = AutoSaveActions(
        detect_changes=lambda: ChangeReport(changed_paths=["settings.json"], first_version=True),
        passphrase_available=lambda: True,
        save_snapshot=lambda message: messages.append(message) or 3,
        prune_automatic=lambda: 0,
        previous_snapshot_id=lambda new_id: None,
        has_saved_versions=unlistable,
    )
    result = AutoSaveManager(actions, ExclusiveFileLock(tmp_path / "autosave.lock")).run()
    assert result.full_copy and not result.first_version
    assert messages == [FULL_COPY_MESSAGE]
    assert setup_save_line(result) == "Saved version 3, a full copy of your settings."
