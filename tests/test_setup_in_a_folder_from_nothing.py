"""``folder use <path>`` on a computer with no config (decision rows 37 and 38).

A setup from nothing is a fresh start. The tool's own history folder is
moved aside, as ``folder use-default`` moves it, and one line says how many
earlier versions went where. Versions already in this computer's subfolder
of the chosen folder stay as they are: they are counted by name and never
block the setup, whatever encryption the user chose. The encryption choice
applies to new versions.
"""

import json

import pytest

from claude_cfg import config as cfg_mod
from claude_cfg.cli import output
from claude_cfg.computer_id import ComputerIdStore
from claude_cfg.history_key_file import write_new_key_file
from claude_cfg.paths import claude_dir, computer_id_file, config_dir, config_file, history_dir, history_key_file
from tests import earlier_versions_helpers as earlier
from tests.earlier_versions_helpers import PLAIN, SPOILED_KINDS, contents, invoke, leave_versions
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


def _subfolder(drive):
    return drive / computer_id_file().read_text().strip()


def _ids(history):
    return [p.name[:3] for p in earlier.version_paths(history)]


def _save(model: str, label: str) -> None:
    write_files(claude_dir(), {"settings.json": json.dumps({"model": model})})
    assert invoke("save", label)[0] == 0


def _moved_folders():
    return sorted(config_dir().glob("history-earlier-*"))


def test_use_moves_the_tools_own_history_aside_and_says_where(monkeypatch, drive):
    left = leave_versions(PLAIN, ["folder", "use-default"], history_dir(), monkeypatch)
    code, text = invoke("folder", "use", drive, "--no-encrypt")
    assert code == 0, text
    [moved] = _moved_folders()
    assert text.splitlines() == [
        f"History folder set: {_subfolder(drive)}",
        f"  Moved the 2 earlier version(s) on this computer to {moved}. They can still be restored from there.",
        "  Encrypted: no.",
        "  Automatic saving is on.",
        "  Saved version 1, the first version of your settings.",
    ]
    assert contents(moved) == left and not history_dir().exists()
    assert _ids(_subfolder(drive)) == ["001"], "nothing was copied from the tool's own folder"


def test_after_use_from_nothing_going_back_to_the_default_folder_works(monkeypatch, drive):
    """Decision row 38 point 1: before, ``use-default`` was refused for good
    with "already holds a different version 1", and ``--no-copy`` made the
    earlier versions the live history."""
    left = leave_versions(PLAIN, ["folder", "use-default"], history_dir(), monkeypatch)
    assert invoke("folder", "use", drive, "--no-encrypt")[0] == 0
    _save("haiku", "on the drive")
    code, text = invoke("folder", "use-default")
    assert code == 0, text
    assert "  Copied 2 version(s)." in text.splitlines()
    assert _ids(history_dir()) == ["001", "002"]
    assert '"on the drive"' in invoke("history")[1]
    [moved] = _moved_folders()
    assert contents(moved) == left


def test_a_folder_setup_that_fails_after_the_move_puts_the_earlier_versions_back(monkeypatch, drive):
    left = leave_versions(PLAIN, ["folder", "use-default"], history_dir(), monkeypatch)

    def disk_full(cfg):
        raise OSError("disk full")

    monkeypatch.setattr(cfg_mod, "save", disk_full)
    code, text = invoke("folder", "use", drive, "--encrypt")
    assert code == 1 and "disk full" in text
    assert _moved_folders() == [] and contents(history_dir()) == left
    assert not config_file().exists() and not history_key_file().exists()


def test_versions_already_in_the_subfolder_are_counted_truly_and_kept(monkeypatch, drive):
    """The last check found "Kept the 2" over a subfolder that held 4."""
    leave_versions(PLAIN, ["folder", "use-default"], history_dir(), monkeypatch)
    assert invoke("folder", "use-default")[0] == 0
    assert invoke("folder", "use", drive, "--no-encrypt")[0] == 0
    for model in ("haiku", "fable"):
        _save(model, model)
    config_file().unlink()
    assert _ids(_subfolder(drive)) == ["001", "002", "003"]
    code, text = invoke("folder", "use", drive, "--no-encrypt")
    assert code == 0, text
    lines = text.splitlines()
    assert lines[1] == "  Kept the 3 version(s) already saved in this folder."
    assert lines[-1] == "  Saved version 4, a full copy of your settings."
    assert "Last saved: version 4" in invoke("status")[1]


@pytest.mark.parametrize("options", [["--no-encrypt"], ["--encrypt"], ["--key-file"]])
@pytest.mark.parametrize("kind", SPOILED_KINDS)
def test_versions_in_the_subfolder_are_never_opened_so_none_can_block_the_setup(
    monkeypatch, tmp_path, drive, kind, options
):
    """Even an encrypted subfolder whose key file is gone for good."""
    earlier.skip_unless_possible(kind)
    left = leave_versions(kind, ["folder", "use", drive], _subfolder_after_setup(drive), monkeypatch)
    if options == ["--key-file"]:
        options = ["--key-file", tmp_path / "a key that opens none of them.key"]
        write_new_key_file(options[1])
    code, text = invoke("folder", "use", drive, *options)
    assert code == 0, text
    assert "  Kept the 2 version(s) already saved in this folder." in text.splitlines()
    assert text.splitlines()[-1].startswith("  Saved version 3, ")
    assert {name: data for name, data in contents(_subfolder(drive)).items() if name in left} == left


def _subfolder_after_setup(drive):
    """The subfolder ``folder use`` makes: this computer's id is made first,
    so the history to spoil is known before the setup runs."""
    return drive / ComputerIdStore(computer_id_file()).load_or_create()


def test_the_set_up_path_kept_line_counts_every_version_in_the_folder(drive):
    """A computer that is set up went back without copying while the drive
    was away, then returns to it: the drive holds 4 versions, 2 of them its
    own copies of the default folder's."""
    assert invoke("folder", "use-default")[0] == 0
    _save("sonnet", "second")
    assert invoke("folder", "use", drive, "--no-encrypt")[0] == 0
    _save("haiku", "third")
    _save("fable", "fourth")
    away = drive.with_name("Backups away")
    drive.rename(away)
    assert invoke("folder", "use-default", "--no-copy")[0] == 0
    away.rename(drive)
    code, text = invoke("folder", "use", drive, "--no-encrypt")
    assert code == 0, text
    assert "  Kept the 4 version(s) already saved in this folder." in text.splitlines()
