"""An earlier history that cannot be listed (decision row 38 point 2).

A history folder at mode 000, or owned by root after a sudo run, made
``folder show``, ``folder use`` and ``folder use-default`` die with a bare
``PermissionError``; a versions folder at mode 000 counted as 0, so setup
started on top of it with nothing said. Both count as holding versions whose
number is not known: they are moved aside like the rest, since a rename
needs no read access, and ``folder show`` says there is an earlier history
it cannot read.
"""

import errno
import json
import os
import stat
import sys
from pathlib import Path

import pytest

from claude_cfg import config as cfg_mod
from claude_cfg.cli import output
from claude_cfg.earlier_history import EarlierVersions, find_earlier_versions
from claude_cfg.earlier_history_move import EarlierHistoryMove
from claude_cfg.errors import HistoryFolderError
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


def _mode(path: Path) -> int:
    return stat.S_IMODE(os.lstat(path).st_mode)


def _refused_unless_owner_may_write(rename):
    """A rename as macOS on Intel does it: a folder its owner may not write
    to cannot be renamed, even within the same parent."""

    def strict(source, destination):
        status = os.lstat(source)
        if stat.S_ISDIR(status.st_mode) and not status.st_mode & stat.S_IWUSR:
            raise PermissionError(errno.EACCES, "Permission denied")
        rename(source, destination)

    return strict


@pytest.fixture
def strict_renaming(monkeypatch):
    monkeypatch.setattr(os, "rename", _refused_unless_owner_may_write(os.rename))


@pytest.fixture
def chmod_calls(monkeypatch):
    """Every path ``os.chmod`` is called on, in order."""
    calls = []
    chmod = os.chmod

    def recorded(path, mode, *args, **kwargs):
        calls.append(Path(path))
        chmod(path, mode, *args, **kwargs)

    monkeypatch.setattr(os, "chmod", recorded)
    return calls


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
    mode_before = _mode(history_dir())
    code, text = invoke("folder", "use-default")
    assert code == 1
    assert _mode(history_dir()) == mode_before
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


@pytest.mark.parametrize("unreadable", [WHOLE_FOLDER], indirect=True)
@pytest.mark.parametrize("command", [["use-default"], ["use", "<drive>", "--no-encrypt"]])
def test_a_history_the_system_will_not_rename_at_mode_000_is_moved_with_owner_access(
    unreadable, drive, command, strict_renaming
):
    arguments = [drive if word == "<drive>" else word for word in command]
    code, text = invoke("folder", *arguments)
    assert code == 0, text
    [moved] = _moved_folders()
    assert (
        f"  Moved the earlier history on this computer, which could not be read, to {moved}. "
        "Its versions can be restored from there once it can be read."
    ) in text.splitlines()
    assert _mode(moved) == 0
    assert contents(_readable_again(moved)) == unreadable


@pytest.mark.parametrize("unreadable", [WHOLE_FOLDER], indirect=True)
def test_a_history_whose_mode_cannot_be_changed_still_refuses_and_changes_nothing(
    unreadable, strict_renaming, monkeypatch
):
    chmod = os.chmod

    def not_the_owner(path, mode, *args, **kwargs):
        if Path(path) == history_dir():
            raise PermissionError(errno.EPERM, "Operation not permitted")
        chmod(path, mode, *args, **kwargs)

    monkeypatch.setattr(os, "chmod", not_the_owner)
    code, text = invoke("folder", "use-default")
    monkeypatch.setattr(os, "chmod", chmod)  # so the fixture can unlock it
    assert code == 1
    assert " ".join(text.split()) == (
        f"The earlier versions in {history_dir()} could not be moved aside to start a new history "
        "(Permission denied). Nothing was changed."
    )
    assert _mode(history_dir()) == 0
    assert _moved_folders() == [] and not config_file().exists()


@pytest.mark.parametrize("unreadable", [WHOLE_FOLDER], indirect=True)
def test_a_failed_setup_puts_a_history_at_mode_000_back_as_it_was(unreadable, strict_renaming, monkeypatch):
    def disk_full(cfg):
        raise OSError("disk full")

    monkeypatch.setattr(cfg_mod, "save", disk_full)
    code, text = invoke("folder", "use-default")
    assert code == 1 and "disk full" in text
    assert _moved_folders() == [] and not config_file().exists()
    assert _mode(history_dir()) == 0
    assert contents(_readable_again(history_dir())) == unreadable


def _locked_history(tmp_path: Path) -> Path:
    folder = tmp_path / "history"
    (folder / "snapshots").mkdir(parents=True)
    folder.chmod(0)
    return folder


def test_a_rename_the_system_allows_changes_no_mode(tmp_path, chmod_calls):
    folder = _locked_history(tmp_path)
    chmod_calls.clear()

    def allowed(source, destination):
        """A system that renames a folder at mode 000, on any platform: the
        chmods here are the test's own and are taken out of the record."""
        own_calls_start = len(chmod_calls)
        os.chmod(source, 0o700)
        os.rename(source, destination)
        os.chmod(destination, 0)
        del chmod_calls[own_calls_start:]

    moved = EarlierHistoryMove(folder, lambda: False, rename=allowed).move_aside()
    try:
        assert chmod_calls == [] and not folder.exists()
        assert moved is not None and _mode(moved.path) == 0
    finally:
        if moved is not None:
            moved.path.chmod(0o700)


def test_a_symlinked_history_is_never_given_owner_access(tmp_path, chmod_calls):
    target = _locked_history(tmp_path / "elsewhere")
    link = tmp_path / "tool" / "history"
    link.parent.mkdir()
    link.symlink_to(target)
    chmod_calls.clear()

    def refused(source, destination):
        raise PermissionError(errno.EACCES, "Permission denied")

    try:
        with pytest.raises(HistoryFolderError, match="could not be moved aside"):
            EarlierHistoryMove(link, lambda: False, rename=refused).move_aside()
        assert chmod_calls == [] and _mode(target) == 0
    finally:
        target.chmod(0o700)
