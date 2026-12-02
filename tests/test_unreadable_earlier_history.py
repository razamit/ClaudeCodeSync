"""An earlier history that cannot be listed (decision row 38 point 2).

A history folder at mode 000, or owned by root after a sudo run, made
``folder show``, ``folder use`` and ``folder use-default`` die with a bare
``PermissionError``; a versions folder at mode 000 counted as 0, so setup
started on top of it with nothing said. Both count as holding versions whose
number is not known: they are moved aside like the rest, since a rename
needs no read access, and ``folder show`` says there is an earlier history
it cannot read.
"""

import json
import os
import sys
from pathlib import Path

import pytest

from claude_cfg.cli import output
from claude_cfg.earlier_history import EarlierVersions, find_earlier_versions
from claude_cfg.paths import claude_dir, config_dir, config_file, history_dir
from tests.earlier_versions_helpers import PLAIN, contents, invoke, leave_versions
from tests.sync_helpers import write_files

pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0,
    reason="an unreadable folder needs POSIX modes and a user other than root",
)

WHOLE_FOLDER = "the history folder"
VERSIONS_FOLDER = "its versions folder"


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


@pytest.fixture(params=[WHOLE_FOLDER, VERSIONS_FOLDER])
def unreadable(request, monkeypatch):
    """Two earlier versions, then the folder ``request.param`` names at mode
    000. Returns what the versions held; every mode is put back afterwards."""
    left = leave_versions(PLAIN, ["folder", "use-default"], history_dir(), monkeypatch)
    locked = history_dir() if request.param == WHOLE_FOLDER else history_dir() / "snapshots"
    locked.chmod(0)
    yield left
    for folder in [history_dir(), *_moved_folders()]:
        for path in (folder, folder / "snapshots"):
            if path.parent.exists() and os.path.lexists(path):
                path.chmod(0o700)


def _moved_folders():
    return sorted(config_dir().glob("history-earlier-*"))


def _readable_again(folder: Path) -> Path:
    folder.chmod(0o700)
    (folder / "snapshots").chmod(0o700)
    return folder


def test_folder_show_says_there_is_an_earlier_history_it_cannot_read(unreadable):
    code, text = invoke("folder", "show")
    assert code == 0, text
    assert text.splitlines()[:2] == [
        "claude-cfg is not set up yet, so nothing is saved.",
        f"This computer has a history from an earlier setup in {history_dir()}, which cannot be read, "
        "so its versions were not counted. Setting it up starts a new history and keeps it.",
    ]
    code, text = invoke("folder", "show", "--json")
    assert code == 0, text
    document = json.loads(text)
    assert (document["setup"], document["history_path"], document["versions"]) == ("none", str(history_dir()), None)


@pytest.mark.parametrize("command", [["use-default"], ["use", "<drive>", "--no-encrypt"]])
def test_setup_moves_an_unreadable_history_aside(unreadable, drive, command):
    arguments = [drive if word == "<drive>" else word for word in command]
    code, text = invoke("folder", *arguments)
    assert code == 0, text
    [moved] = _moved_folders()
    assert (
        f"  Moved the earlier history on this computer, which could not be read, to {moved}. "
        "Its versions can be restored from there once it can be read."
    ) in text.splitlines()
    assert text.splitlines()[-1] == "  Saved version 1, the first version of your settings."
    assert contents(_readable_again(moved)) == unreadable


def test_an_unreadable_history_that_cannot_be_moved_refuses_and_changes_nothing(unreadable, monkeypatch):
    def refused(source, destination):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(os, "rename", refused)
    code, text = invoke("folder", "use-default")
    assert code == 1
    assert " ".join(text.split()) == (
        f"The earlier versions in {history_dir()} could not be moved aside to start a new history "
        "(Permission denied). Nothing was changed."
    )
    assert _moved_folders() == [] and not config_file().exists()


def test_a_missing_or_empty_history_is_not_an_earlier_one(tmp_path):
    assert find_earlier_versions(tmp_path / "not there") is None
    (tmp_path / "empty" / "snapshots").mkdir(parents=True)
    assert find_earlier_versions(tmp_path / "empty") is None
    (tmp_path / "a file").write_text("not a folder")
    assert find_earlier_versions(tmp_path / "a file") is None


def test_a_history_whose_parent_cannot_be_searched_counts_as_unreadable(tmp_path):
    parent = tmp_path / "tool"
    (parent / "history").mkdir(parents=True)
    parent.chmod(0o600)
    try:
        assert find_earlier_versions(parent / "history") == EarlierVersions(parent / "history", None)
    finally:
        parent.chmod(0o700)
