"""``--from`` with ``--key-file`` checks the key against a version it can read.

A newest encrypted version that cannot be read (no permission, or a file
only half downloaded) is passed over for the next newest, and a key file is
refused only when no encrypted version opens with it. Whether a history
holds encrypted versions is decided from the names first, so a history with
an encrypted name never has its other files opened for that check.
"""

import os
import sys

import pytest
from typer.testing import CliRunner

from claude_cfg import other_history
from claude_cfg.cli import app, output
from claude_cfg.history_key_file import read_key, write_new_key_file
from claude_cfg.other_history import OtherHistory, wrong_key_file_message
from tests.folder_helpers import save_versions

runner = CliRunner()


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 300)


@pytest.fixture
def laptop(tmp_path):
    key_file = tmp_path / "copy-of-a.key"
    write_new_key_file(key_file)
    folder = tmp_path / "drive" / "laptop-aaaaaa"
    save_versions(folder, tmp_path / "a-claude", ["one", "two"], read_key(key_file))
    return folder, key_file


def _history(folder, key_file):
    result = runner.invoke(app, ["history", "--from", str(folder), "--key-file", str(key_file)])
    return result.exit_code, " ".join(result.output.split())


def _newest(folder):
    return sorted((folder / "snapshots").iterdir())[-1]


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="needs POSIX modes and a user other than root")
def test_a_newest_version_that_cannot_be_read_is_passed_over(laptop):
    folder, key_file = laptop
    newest = _newest(folder)
    os.chmod(newest, 0)
    try:
        code, text = _history(folder, key_file)
    finally:
        os.chmod(newest, 0o600)
    assert code == 0, text
    assert "one" in text and "PermissionError" not in text


def test_a_half_downloaded_newest_version_does_not_refuse_the_right_key_file(laptop):
    folder, key_file = laptop
    newest = _newest(folder)
    whole = newest.read_bytes()
    newest.write_bytes(whole[: len(whole) // 2])
    code, text = _history(folder, key_file)
    assert code == 0, text
    assert "does not open" not in text


def test_a_wrong_key_file_is_still_refused_with_the_newest_version_it_tried(laptop, tmp_path):
    folder, _ = laptop
    wrong = tmp_path / "wrong.key"
    write_new_key_file(wrong)
    code, text = _history(folder, wrong)
    assert code == 1 and text == wrong_key_file_message(2)


def test_an_encrypted_name_is_enough_and_no_file_is_opened_for_the_check(tmp_path, monkeypatch):
    key_file = tmp_path / "copy-of-a.key"
    write_new_key_file(key_file)
    folder = tmp_path / "drive" / "laptop-aaaaaa"
    save_versions(folder, tmp_path / "a-claude", ["one", "two"])
    save_versions(folder, tmp_path / "a-claude", ["three"], read_key(key_file))
    opened = []
    real_check = other_history._starts_with_envelope
    monkeypatch.setattr(other_history, "_starts_with_envelope", lambda path: opened.append(path) or real_check(path))
    assert OtherHistory(folder.resolve()).holds_encrypted_versions() is True
    assert opened == []
