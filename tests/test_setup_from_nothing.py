"""Setting a computer up from nothing (decision rows 34 and 37): ``folder
use-default`` is the plugin's own folder choice, ``folder use <path>`` a
chosen folder. Neither goes through a default config written first, and both
save at once: the first version into an empty history, a full copy into one
that holds versions. What an earlier setup left behind is in
tests/test_setup_over_earlier_versions.py and
tests/test_setup_in_a_folder_from_nothing.py."""

import json
import os
import stat
import sys

import pytest
from typer.testing import CliRunner

from claude_cfg import config as cfg_mod
from claude_cfg import core
from claude_cfg.autosave_manager import AutoSaveOutcome, AutoSaveResult
from claude_cfg.cli import app, folder_commands, output
from claude_cfg.cli.folder_output import setup_save_line
from claude_cfg.default_history import build_default_config
from claude_cfg.folder_switch_result import FolderSwitchResult
from claude_cfg.folder_switch_guard import SwitchCleanup
from claude_cfg.paths import (
    backups_dir,
    claude_dir,
    computer_id_file,
    config_file,
    history_dir,
    history_key_file,
)
from claude_cfg.history_key_file import read_key, write_new_key_file
from claude_cfg.program_name import PROGRAM_NAME_ENV
from claude_cfg.providers import get_provider
from claude_cfg.save_at_setup import SaveAtSetup
from tests.sync_helpers import write_files

runner = CliRunner()
POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")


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


def _invoke(*arguments):
    result = runner.invoke(app, [str(argument) for argument in arguments])
    return result.exit_code, result.output


def _mode(path) -> int:
    return stat.S_IMODE(os.stat(path).st_mode)


def _entries(cfg):
    return core.build_snapshot_store(cfg, get_provider(cfg), allow_plain=True).list_entries()


class _FailingSave:
    def run(self) -> AutoSaveResult:
        return AutoSaveResult(AutoSaveOutcome.FAILED, reason="disk full")


@pytest.mark.parametrize("plugin", [False, True])
def test_use_default_from_nothing_sets_up_the_plugins_own_folder(monkeypatch, plugin):
    if plugin:
        monkeypatch.setenv(PROGRAM_NAME_ENV, "config-history")
    code, text = _invoke("folder", "use-default")
    assert code == 0, text
    assert text.splitlines() == [
        f"History folder set: {history_dir()}",
        "  Encrypted: no.",
        "  Automatic saving is on.",
        "  Saved version 1, the first version of your settings.",
    ]
    assert json.loads(config_file().read_text()) == build_default_config()
    assert history_dir().is_dir()


@POSIX_ONLY
def test_use_default_from_nothing_makes_everything_owner_only(isolated_home):
    history_dir().mkdir(parents=True)
    history_dir().chmod(0o755)
    assert _invoke("folder", "use-default")[0] == 0
    assert _mode(history_dir()) == 0o700
    assert _mode(config_file()) == 0o600


def test_use_default_when_already_set_up_that_way_changes_nothing():
    assert _invoke("folder", "use-default")[0] == 0
    before = config_file().read_bytes()
    code, text = _invoke("folder", "use-default")
    assert code == 0
    assert text.strip() == f"Already saving to {history_dir()}. Nothing was changed."
    assert config_file().read_bytes() == before


def test_use_default_from_nothing_can_encrypt():
    code, text = _invoke("folder", "use-default", "--encrypt")
    assert code == 0, text
    saved = json.loads(config_file().read_text())
    assert saved["encryption"]["enabled"] is True
    assert saved["encryption"]["key_file"] == str(history_key_file())
    assert history_key_file().is_file()


def test_the_first_version_is_saved_the_way_the_session_hook_saves_it():
    assert _invoke("folder", "use-default")[0] == 0
    entries = _entries(build_default_config())
    assert [(e.snapshot_id, e.message, e.automatic) for e in entries] == [(1, "auto: first version", True)]
    assert _invoke("session-hook", "start")[1] == "", "nothing changed since setup saved it"
    write_files(claude_dir(), {"settings.json": '{"model": "sonnet"}'})
    message = json.loads(_invoke("session-hook", "start")[1])["systemMessage"]
    assert message.startswith("claude-cfg: saved version 2 (1 file changed: settings.json)")


def test_the_first_version_is_encrypted_when_the_setup_encrypts(drive):
    code, text = _invoke("folder", "use", drive, "--encrypt")
    assert code == 0, text
    assert text.splitlines()[-1] == "  Saved version 1, the first version of your settings."
    files = list((drive / computer_id_file().read_text().strip() / "snapshots").iterdir())
    assert [f.name.endswith(".zip.enc") for f in files] == [True]


def test_a_failed_first_save_keeps_the_setup_and_the_next_session_saves(monkeypatch):
    working_save = folder_commands.build_autosave_manager
    monkeypatch.setattr(folder_commands, "build_autosave_manager", lambda cfg: _FailingSave())
    code, text = _invoke("folder", "use-default")
    assert code == 0, text
    assert text.splitlines()[-1] == (
        "  Your settings could not be saved yet (disk full). They will be saved at the next session start."
    )
    assert config_file().is_file()
    monkeypatch.setattr(folder_commands, "build_autosave_manager", working_save)
    message = json.loads(_invoke("session-hook", "start")[1])["systemMessage"]
    assert message == "claude-cfg: saved version 1, the first version of your settings."


def test_the_save_at_setup_never_raises_and_also_runs_over_a_history_that_holds_versions():
    switched = FolderSwitchResult(history_path=history_dir(), unchanged=False, encrypted=False, autosave_on=True)

    def unreadable():
        raise OSError("config gone")

    failed = SaveAtSetup(unreadable, lambda cfg: None, lambda cfg: 0).save_after(switched)
    assert (failed.outcome, failed.reason) == (AutoSaveOutcome.FAILED, "config gone")
    full_copy = AutoSaveResult(AutoSaveOutcome.SAVED, snapshot_id=3, full_copy=True)
    kept = SaveAtSetup(dict, lambda cfg: full_copy, lambda cfg: 2)
    assert kept.save_after(switched) == full_copy


@pytest.mark.parametrize("outcome", [AutoSaveOutcome.NO_CHANGES, AutoSaveOutcome.LOCKED])
@pytest.mark.parametrize("before", [0, 2])
def test_nothing_is_said_about_the_save_at_setup_when_a_hook_saved_meanwhile(outcome, before):
    """A session hook saved a version between the count and this save: a
    line saying there were no files, or that the save failed, would be untrue."""
    switched = FolderSwitchResult(history_path=history_dir(), unchanged=False, encrypted=False, autosave_on=True)
    counts = iter([before, before + 1])
    meanwhile = SaveAtSetup(dict, lambda cfg: AutoSaveResult(outcome), lambda cfg: next(counts))
    assert meanwhile.save_after(switched) is None
    unchanged = SaveAtSetup(dict, lambda cfg: AutoSaveResult(outcome), lambda cfg: before)
    assert unchanged.save_after(switched) == AutoSaveResult(outcome)


def test_a_full_copy_saved_at_setup_is_not_called_the_first_version():
    saved = AutoSaveResult(AutoSaveOutcome.SAVED, snapshot_id=3, full_copy=True)
    assert setup_save_line(saved) == "Saved version 3, a full copy of your settings."


@pytest.mark.parametrize("result, reason", [
    (AutoSaveResult(AutoSaveOutcome.LOCKED), "another save was running on this computer"),
    (AutoSaveResult(AutoSaveOutcome.NO_PASSPHRASE), "no key or passphrase was available"),
    (AutoSaveResult(AutoSaveOutcome.FOLDER_UNAVAILABLE, reason="the history folder /x is not available"),
     "the history folder /x is not available"),
])
def test_each_failed_save_at_setup_says_why_and_that_the_next_session_saves(result, reason):
    assert setup_save_line(result) == (
        f"Your settings could not be saved yet ({reason}). They will be saved at the next session start."
    )


def test_with_no_settings_files_setup_says_no_version_was_saved_yet(isolated_home):
    (claude_dir() / "settings.json").unlink()
    code, text = _invoke("folder", "use-default")
    assert code == 0, text
    assert text.splitlines()[-1] == "  No version was saved yet: there are no settings files to save."
    assert _entries(build_default_config()) == []


def test_init_from_nothing_saves_only_its_own_first_push(tmp_path):
    store = tmp_path / "chosen"
    answers = ["local", str(store), "n", "n", "n"]
    result = runner.invoke(app, ["init"], input="\n".join(answers) + "\n")
    assert result.exit_code == 0, result.output
    assert "the first version of your settings" not in result.output
    assert [p.name.split("_")[-2] for p in (store / "snapshots").iterdir()] == ["initial"]


def test_use_default_no_copy_from_nothing_is_the_same_as_without_it():
    code, text = _invoke("folder", "use-default", "--no-copy")
    assert code == 0, text
    assert text.splitlines() == [
        f"History folder set: {history_dir()}",
        "  Encrypted: no.",
        "  Automatic saving is on.",
        "  Saved version 1, the first version of your settings.",
    ]


def test_use_with_a_key_file_from_another_computer_from_nothing(drive, tmp_path):
    copy = tmp_path / "usb" / "laptop.key"
    write_new_key_file(copy)
    code, text = _invoke("folder", "use", drive, "--key-file", copy)
    assert code == 0, text
    assert read_key(history_key_file()) == read_key(copy)
    assert f"Encrypted with the key from {copy}, kept on this computer at {history_key_file()}" in text
    assert text.splitlines()[-1] == "  Saved version 1, the first version of your settings."
    saved = json.loads(config_file().read_text())
    assert saved["encryption"]["enabled"] is True and saved["encryption"]["key_file"] == str(history_key_file())


def test_use_from_nothing_works_directly_with_no_versions_copied(drive):
    code, text = _invoke("folder", "use", drive, "--no-encrypt")
    assert code == 0, text
    subfolder = drive / computer_id_file().read_text().strip()
    assert text.splitlines() == [
        f"History folder set: {subfolder}",
        "  Encrypted: no.",
        "  Automatic saving is on.",
        "  Saved version 1, the first version of your settings.",
    ]
    saved = json.loads(config_file().read_text())
    assert saved["history_folder"]["path"] == str(drive)
    assert saved["local"] == {"path": str(subfolder), "create_missing": False}
    assert saved["autosave"] == {"enabled": True, "keep": 50}
    assert not history_dir().exists(), "no default history was made on the way"
    assert not backups_dir().exists(), "there was no old config to keep a copy of"


def test_a_failed_use_from_nothing_writes_no_config(tmp_path, drive):
    """A key file that cannot be used stops the switch before anything is written."""
    not_a_key = tmp_path / "not-a-key.txt"
    not_a_key.write_text("not a key")
    code, _ = _invoke("folder", "use", drive, "--key-file", not_a_key)
    assert code == 1
    assert not config_file().exists()
    assert not history_dir().exists()
    assert list(drive.iterdir()) == []


def test_a_use_from_nothing_that_fails_after_the_key_and_id_were_made_cleans_up(monkeypatch, drive):
    """The latest point a switch can fail: writing the config, after the key
    file, the computer id and the subfolder were made. All of them go again."""

    def disk_full(cfg):
        raise OSError("disk full")

    monkeypatch.setattr(cfg_mod, "save", disk_full)
    code, text = _invoke("folder", "use", drive, "--encrypt")
    assert code == 1
    assert "disk full" in text
    assert not config_file().exists()
    assert not history_key_file().exists()
    assert not computer_id_file().exists()
    assert list(drive.iterdir()) == []
    assert not history_dir().exists()


def test_the_cleanup_counts_a_missing_config_as_not_written(tmp_path):
    """The config is written in one step, so with none on disk the switch did
    not get that far, and what it made is removed again."""

    def no_config():
        raise FileNotFoundError("no config")

    made = tmp_path / "made by the switch"
    made.mkdir()
    cleanup = SwitchCleanup(no_config)
    cleanup.created.made_folder(made)
    cleanup.writing_config(build_default_config())
    cleanup.after_failure()
    assert not made.exists()
