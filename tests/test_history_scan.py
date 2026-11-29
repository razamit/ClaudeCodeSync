"""(b) Scanning a folder: one history per computer subfolder, plus a history at
the top made by ``init``, read-only, with a JSON form for the skill."""

import json

import pytest
from typer.testing import CliRunner

from claude_cfg.cli import app, output
from claude_cfg.history_key_file import read_key, write_new_key_file
from claude_cfg.history_scan import HistoryScanManager
from claude_cfg.paths import config_file
from tests.folder_helpers import save_versions
from tests.sync_helpers import read_tree

runner = CliRunner()


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 300)


@pytest.fixture
def drive(tmp_path):
    folder = tmp_path / "My Drive" / "Claude"
    folder.mkdir(parents=True)
    key_path = tmp_path / "a.key"
    write_new_key_file(key_path)
    save_versions(folder / "laptop-aaaaaa", tmp_path / "src-a", ["one", "two", "three"], read_key(key_path))
    save_versions(folder / "desktop-bbbbbb", tmp_path / "src-b", ["only"])
    save_versions(folder, tmp_path / "src-june", ["june setup", "june two"])
    (folder / "unrelated").mkdir()
    (folder / "unrelated" / "notes.txt").write_text("x")
    return folder


def test_scan_lists_each_computer_and_the_root_history(drive):
    found = {h.path.name if h.kind == "computer" else "ROOT": h for h in HistoryScanManager(None).scan(drive)}
    assert set(found) == {"laptop-aaaaaa", "desktop-bbbbbb", "ROOT"}
    laptop = found["laptop-aaaaaa"]
    assert (laptop.versions, laptop.newest_version, laptop.encrypted) == (3, 3, True)
    assert laptop.computer_id == "laptop-aaaaaa"
    assert found["desktop-bbbbbb"].encrypted is False
    root = found["ROOT"]
    assert root.kind == "root" and root.computer_id is None and root.versions == 2
    assert root.path == drive


def test_scan_changes_nothing(drive, isolated_home):
    before = read_tree(drive)
    result = runner.invoke(app, ["folder", "scan", str(drive), "--json"])
    assert result.exit_code == 0, result.output
    assert read_tree(drive) == before
    assert not config_file().exists()


def test_scan_json_shape(drive):
    result = runner.invoke(app, ["folder", "scan", str(drive) + "/", "--json"])
    assert result.exit_code == 0, result.output
    document = json.loads(result.output)
    assert document["folder"] == str(drive)
    by_kind = {(h["kind"], h["computer_id"]): h for h in document["histories"]}
    laptop = by_kind[("computer", "laptop-aaaaaa")]
    assert set(laptop) == {
        "kind", "computer_id", "computer_name", "path", "versions", "newest_version",
        "newest_timestamp", "encrypted", "encrypted_versions", "empty_version_files",
        "this_computer",
    }
    assert laptop["versions"] == 3 and laptop["encrypted"] is True
    assert laptop["path"] == str(drive / "laptop-aaaaaa")
    root = by_kind[("root", None)]
    assert root["versions"] == 2 and root["encrypted"] is False


def test_readable_scan_labels_the_root_history(drive):
    result = runner.invoke(app, ["folder", "scan", str(drive)])
    assert result.exit_code == 0, result.output
    assert "laptop-aaaaaa" in result.output and "desktop-bbbbbb" in result.output
    assert "top of this folder" in result.output


def test_scan_survives_an_empty_version_file(drive):
    newest = sorted((drive / "desktop-bbbbbb" / "snapshots").iterdir())[-1]
    newest.write_bytes(b"")
    (drive / "desktop-bbbbbb" / "index.json").unlink()
    found = [h for h in HistoryScanManager(None).scan(drive) if h.computer_id == "desktop-bbbbbb"]
    assert found[0].versions == 1 and found[0].empty_files == 1


def test_scan_of_a_missing_folder_is_an_error_that_creates_nothing(tmp_path):
    missing = tmp_path / "Google Drive"
    result = runner.invoke(app, ["folder", "scan", str(missing)])
    assert result.exit_code == 1
    assert "does not exist" in result.output
    assert not missing.exists()


def test_scan_of_an_empty_folder_says_so(tmp_path):
    result = runner.invoke(app, ["folder", "scan", str(tmp_path)])
    assert result.exit_code == 0
    assert "No history found" in result.output
    document = json.loads(runner.invoke(app, ["folder", "scan", str(tmp_path), "--json"]).output)
    assert document["histories"] == []
