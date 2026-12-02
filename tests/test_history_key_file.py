"""The generated key file: owner-only, never printed, and a passphrase source."""

import os
import stat
import sys

import pytest

from claude_cfg import history_key_file as key_mod
from claude_cfg.config import KEY_FILE_SETTING
from claude_cfg.errors import KeyFileError
from claude_cfg.history_key_file import (
    KEY_FILE_HEADER,
    install_key_copy,
    read_key,
    write_new_key_file,
)
from claude_cfg.passphrase import PassphraseResolver, passphrase_available_without_prompt

POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="POSIX file modes")


def test_new_key_file_holds_a_header_and_a_random_key(tmp_path):
    path = tmp_path / "tool" / "history-folder.key"
    write_new_key_file(path)
    lines = path.read_text().splitlines()
    assert lines[0] == KEY_FILE_HEADER
    assert len(lines[1]) == 43
    assert read_key(path) == lines[1]
    other = tmp_path / "other.key"
    write_new_key_file(other)
    assert read_key(other) != read_key(path)


@POSIX_ONLY
def test_new_key_file_is_owner_only(tmp_path):
    path = tmp_path / "history-folder.key"
    write_new_key_file(path)
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_an_existing_key_file_is_never_overwritten(tmp_path):
    path = tmp_path / "history-folder.key"
    write_new_key_file(path)
    before = path.read_bytes()
    with pytest.raises(KeyFileError):
        write_new_key_file(path)
    assert path.read_bytes() == before


@POSIX_ONLY
def test_key_file_that_cannot_be_made_owner_only_is_removed_and_refused(tmp_path, monkeypatch):
    path = tmp_path / "history-folder.key"
    monkeypatch.setattr(key_mod, "_permission_bits", lambda p: 0o644)
    with pytest.raises(KeyFileError) as raised:
        write_new_key_file(path)
    assert "owner-only" in str(raised.value)
    assert not path.exists()


def test_reading_errors_name_the_path_but_never_the_key(tmp_path):
    missing = tmp_path / "nope.key"
    with pytest.raises(KeyFileError) as raised:
        read_key(missing)
    assert str(missing) in str(raised.value)
    bad = tmp_path / "bad.key"
    bad.write_text("not a key at all, just text that is long enough to look like one")
    with pytest.raises(KeyFileError) as raised:
        read_key(bad)
    assert "not a key at all" not in str(raised.value)


def test_a_key_pasted_alone_is_accepted(tmp_path):
    original = tmp_path / "a.key"
    write_new_key_file(original)
    pasted = tmp_path / "pasted.key"
    pasted.write_text(read_key(original) + "\n")
    assert read_key(pasted) == read_key(original)


def test_install_copies_a_key_into_the_tool_folder(tmp_path):
    source = tmp_path / "usb" / "copy.key"
    write_new_key_file(source)
    destination = tmp_path / "tool" / "history-folder.key"
    install_key_copy(source, destination)
    assert read_key(destination) == read_key(source)
    install_key_copy(source, destination)  # the same key again is fine


def test_install_refuses_to_replace_a_different_key(tmp_path):
    source = tmp_path / "copy.key"
    write_new_key_file(source)
    destination = tmp_path / "history-folder.key"
    write_new_key_file(destination)
    before = destination.read_bytes()
    with pytest.raises(KeyFileError) as raised:
        install_key_copy(source, destination)
    assert "different key" in str(raised.value)
    assert destination.read_bytes() == before


def _key_cfg(path) -> dict:
    return {"encryption": {"enabled": True, KEY_FILE_SETTING: str(path)}}


def test_resolver_reads_the_key_file_without_prompting(tmp_path):
    path = tmp_path / "history-folder.key"
    write_new_key_file(path)
    asked = []
    resolver = PassphraseResolver(
        _key_cfg(path), environ={}, prompt=lambda: asked.append(1) or "typed",
        stdin_is_tty=lambda: True,
    )
    assert resolver.resolve() == read_key(path)
    assert asked == []


def test_key_file_wins_over_a_saved_passphrase(tmp_path):
    path = tmp_path / "history-folder.key"
    write_new_key_file(path)
    cfg = _key_cfg(path)
    cfg["encryption"]["passphrase"] = "old"
    assert PassphraseResolver(cfg, environ={}).resolve() == read_key(path)


def test_missing_key_file_is_an_error_not_a_prompt(tmp_path):
    asked = []
    resolver = PassphraseResolver(
        _key_cfg(tmp_path / "gone.key"), environ={},
        prompt=lambda: asked.append(1) or "typed", stdin_is_tty=lambda: True,
    )
    with pytest.raises(KeyFileError):
        resolver.resolve()
    assert asked == []


def test_configured_key_file_counts_as_available_without_prompt(tmp_path):
    assert passphrase_available_without_prompt(_key_cfg(tmp_path / "k.key"), environ={})
