"""The computer id: readable, stable per computer, safe as a folder name everywhere."""

import re

import pytest

from claude_cfg.computer_id import (
    MAX_READABLE_CHARACTERS,
    ComputerIdStore,
    is_safe_folder_name,
    make_computer_id,
)
from claude_cfg.paths import computer_id_file, config_dir

_FORBIDDEN = set('"*:<>?/\\|')
_WINDOWS_RESERVED = {"con", "prn", "aux", "nul"} | {f"com{n}" for n in range(1, 10)} | {
    f"lpt{n}" for n in range(1, 10)
}


@pytest.mark.parametrize(
    "machine",
    [
        "Amits-MacBook-Pro.local",
        "DESKTOP-ABC123",
        'we<i>rd:na*me?"|/\\',
        "con",
        "LPT1",
        "  spaced name.  ",
        "a" * 200,
        "",
        "...",
        "naïve-machine-名前",
    ],
)
def test_ids_are_safe_folder_names(machine):
    computer_id = make_computer_id(machine, "ab12cd")
    assert is_safe_folder_name(computer_id)
    assert not (_FORBIDDEN & set(computer_id))
    assert not computer_id.endswith((".", " "))
    assert computer_id.split(".")[0].lower() not in _WINDOWS_RESERVED
    assert len(computer_id) <= MAX_READABLE_CHARACTERS + 7
    assert re.fullmatch(r"[a-z0-9-]+-ab12cd", computer_id)


def test_id_is_readable_from_the_machine_name():
    assert make_computer_id("Amits-MacBook-Pro.local", "3fa9c1") == "amits-macbook-pro-local-3fa9c1"


def test_empty_machine_name_still_gives_an_id():
    assert make_computer_id("", "3fa9c1") == "computer-3fa9c1"


@pytest.mark.parametrize(
    "name",
    ["", ".", "..", "con", "a:b", "a/b", "trailing.", "trailing ", "x" * 80, "nul.txt", "a\nb"],
)
def test_unsafe_names_are_refused(name):
    assert not is_safe_folder_name(name)


def test_id_is_created_once_and_stays_the_same(isolated_home):
    store = ComputerIdStore(computer_id_file())
    assert store.load() is None
    first = store.load_or_create(machine_name=lambda: "Box", suffix_factory=lambda: "aaaaaa")
    second = store.load_or_create(machine_name=lambda: "Other", suffix_factory=lambda: "bbbbbb")
    assert first == second == "box-aaaaaa"
    assert computer_id_file().parent == config_dir()
    assert computer_id_file().read_text().strip() == "box-aaaaaa"


def test_two_computers_with_the_same_name_get_different_ids(tmp_path):
    first = ComputerIdStore(tmp_path / "a" / "computer-id").load_or_create(lambda: "Box")
    second = ComputerIdStore(tmp_path / "b" / "computer-id").load_or_create(lambda: "Box")
    assert first != second
    assert first.startswith("box-") and second.startswith("box-")


def test_a_damaged_id_file_is_not_used(tmp_path):
    path = tmp_path / "computer-id"
    path.write_text("../escape")
    store = ComputerIdStore(path)
    assert store.load() is None
    fresh = store.load_or_create(lambda: "Box", suffix_factory=lambda: "cccccc")
    assert fresh == "box-cccccc"
