"""G4: the folder a user names, with real-world spellings, and the folders refused.
Also the providers that never create a chosen folder."""

from pathlib import Path

import pytest

from claude_cfg.errors import HistoryFolderError, HistoryFolderUnavailableError
from claude_cfg.history_folder import folder_problem, is_same_or_inside, resolve_chosen_folder, resolve_existing_folder
from claude_cfg.paths import CLAUDE_CFG_HOME_ENV, claude_dir, config_dir
from claude_cfg.providers.local import LocalProvider
from claude_cfg.providers.read_only_local import ReadOnlyLocalProvider

DRIVE_NAME = "GoogleDrive-name@example.com"


def _drive_folder(home) -> "Path":  # noqa: F821
    folder = home / "Library" / "CloudStorage" / DRIVE_NAME / "My Drive" / "Backups" / "Clàude é"
    folder.mkdir(parents=True)
    return folder


def test_tilde_spaces_email_non_ascii_and_trailing_slash_are_accepted(isolated_home):
    folder = _drive_folder(isolated_home)
    raw = f"~/Library/CloudStorage/{DRIVE_NAME}/My Drive/Backups/Clàude é/"
    assert resolve_chosen_folder(raw) == folder.resolve()


def test_relative_path_is_refused(isolated_home):
    with pytest.raises(HistoryFolderError) as raised:
        resolve_chosen_folder("Backups/Claude")
    assert "full path" in str(raised.value)


def test_missing_folder_is_refused_and_not_created(isolated_home):
    missing = isolated_home / "Google Drive" / "Claude"
    with pytest.raises(HistoryFolderUnavailableError) as raised:
        resolve_chosen_folder(str(missing))
    assert "does not exist" in str(raised.value)
    assert "sync app" in str(raised.value)
    assert not missing.exists() and not missing.parent.exists()


def test_a_file_is_not_a_folder(isolated_home):
    a_file = isolated_home / "notes.txt"
    a_file.write_text("x")
    with pytest.raises(HistoryFolderError) as raised:
        resolve_chosen_folder(str(a_file))
    assert "not a folder" in str(raised.value)


@pytest.mark.parametrize("inside", ["claude", "tool"])
def test_folders_inside_the_claude_or_tool_folder_are_refused(isolated_home, inside):
    base = claude_dir() if inside == "claude" else config_dir()
    folder = base / "sub"
    folder.mkdir(parents=True)
    with pytest.raises(HistoryFolderError) as raised:
        resolve_chosen_folder(str(folder))
    assert "inside" in str(raised.value)
    with pytest.raises(HistoryFolderError):
        resolve_chosen_folder(str(base))


def test_same_or_inside_ignores_letter_case():
    base = Path("/Users/Amit/Library/CloudStorage/My Drive")
    assert is_same_or_inside(Path("/users/amit/library/cloudstorage/my drive"), base)
    assert is_same_or_inside(Path("/USERS/AMIT/Library/CloudStorage/MY DRIVE/Claude/laptop"), base)
    assert not is_same_or_inside(Path("/users/amit/library/cloudstorage/my drive copy"), base)
    assert not is_same_or_inside(Path("/users/amit/library"), base)


def test_folder_holding_the_tool_folder_is_refused(isolated_home, tmp_path, monkeypatch):
    drive = tmp_path / "drive"
    monkeypatch.setenv(CLAUDE_CFG_HOME_ENV, str(drive / "tool"))
    (drive / "tool").mkdir(parents=True)
    with pytest.raises(HistoryFolderError) as raised:
        resolve_chosen_folder(str(drive))
    assert "key file" in str(raised.value)


def test_scan_folder_only_needs_to_exist(isolated_home):
    folder = _drive_folder(isolated_home)
    assert resolve_existing_folder(str(folder) + "/") == folder.resolve()
    with pytest.raises(HistoryFolderUnavailableError):
        resolve_existing_folder(str(isolated_home / "nope"))


def _settings_cfg(chosen, computer_id="box-aaaaaa") -> dict:
    return {
        "storage": "local",
        "local": {"path": str(chosen / computer_id), "create_missing": False},
        "history_folder": {"path": str(chosen), "computer_id": computer_id},
    }


def test_provider_for_a_chosen_folder_never_creates_it(tmp_path):
    chosen = tmp_path / "drive" / "Claude"
    provider = LocalProvider(_settings_cfg(chosen))
    with pytest.raises(HistoryFolderUnavailableError):
        provider.upload("snapshots/001_20260101T000000_x_aaaaaa.zip", b"zip")
    with pytest.raises(HistoryFolderUnavailableError):
        provider.list_keys("snapshots/")
    assert not (tmp_path / "drive").exists()


def test_provider_writes_inside_an_existing_subfolder(tmp_path):
    chosen = tmp_path / "Claude"
    (chosen / "box-aaaaaa").mkdir(parents=True)
    provider = LocalProvider(_settings_cfg(chosen))
    provider.upload("snapshots/001_20260101T000000_x_aaaaaa.zip", b"zip")
    assert provider.list_keys("snapshots/") == ["snapshots/001_20260101T000000_x_aaaaaa.zip"]


def test_folder_problem_names_the_chosen_folder(tmp_path):
    chosen = tmp_path / "Claude"
    cfg = _settings_cfg(chosen)
    assert str(chosen) in folder_problem(cfg)
    chosen.mkdir()
    assert "box-aaaaaa" in folder_problem(cfg)
    (chosen / "box-aaaaaa").mkdir()
    assert folder_problem(cfg) is None
    assert folder_problem({"storage": "local", "local": {"path": str(tmp_path)}}) is None


def test_read_only_provider_refuses_writes(tmp_path):
    (tmp_path / "snapshots").mkdir()
    provider = ReadOnlyLocalProvider(tmp_path)
    with pytest.raises(HistoryFolderError):
        provider.upload("index.json", b"{}")
    with pytest.raises(HistoryFolderError):
        provider.delete("index.json")
    assert provider.list_keys("snapshots/") == []
    assert not (tmp_path / "index.json").exists()
