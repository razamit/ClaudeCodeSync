"""Windows reserved characters are refused, and save on Windows leaves out
a file whose name the Windows rule refuses.

The checker's findings (reasoned, Windows only): with the Windows split,
names holding ``* ? " < > |`` or a control character still passed. And
save did not apply the Windows rule at all, so a file such as ``aux.md``
saved on a Windows computer made every version holding it impossible to
open on that same computer. The Windows flag is passed in, so these run on
any system.
"""

import zipfile
from io import BytesIO

import pytest

from claude_cfg import core
from claude_cfg import snapshot as snap
from claude_cfg import snapshot_names
from claude_cfg.cli import output
from claude_cfg.errors import UnsafeSnapshotEntryError
from claude_cfg.paths import claude_dir
from claude_cfg.snapshot_names import check_member_name
from claude_cfg.tracked_files import list_tracked_files, names_windows_cannot_hold
from tests.memory_provider import MemoryProvider
from tests.sync_helpers import write_files

RESERVED_CHARACTER_FORMS = [
    "commands/a*.md", "commands/what?.md", 'commands/say"hi".md', "commands/<x>.md",
    "commands/a>b.md", "commands/a|b.md", "commands/tab\there.md", "commands/nul\x00.md",
    "commands/unit\x1f.md", "commands/bell\x07/x.md",
]


@pytest.mark.parametrize("name", RESERVED_CHARACTER_FORMS)
def test_a_name_with_a_reserved_character_is_refused_with_the_windows_split(name):
    with pytest.raises(UnsafeSnapshotEntryError, match="Windows cannot hold"):
        check_member_name(name, windows=True)


@pytest.mark.parametrize("name", RESERVED_CHARACTER_FORMS)
def test_the_same_names_stay_legal_with_the_posix_split(name):
    check_member_name(name, windows=False)


def test_space_and_other_printable_characters_stay_legal_on_windows():
    check_member_name("commands/my notes (draft) #1 & more.md", windows=True)
    check_member_name("commands/\x7f-is-not-reserved.md", windows=True)


def test_save_on_windows_leaves_out_a_file_named_like_a_device(tmp_path):
    write_files(tmp_path, {"commands/aux.md": "a", "commands/keep.md": "k", "con.txt": "c"})
    tracked = ["commands/", "con.txt"]
    assert list_tracked_files(tracked, tmp_path, windows=True) == ["commands/keep.md"]
    assert names_windows_cannot_hold(tracked, tmp_path, windows=True) == ["commands/aux.md", "con.txt"]
    archive = zipfile.ZipFile(BytesIO(snap.create_zip(tracked, tmp_path, 1, "m", windows=True)))
    assert "commands/aux.md" not in archive.namelist()
    assert "commands/keep.md" in archive.namelist()


def test_save_elsewhere_keeps_the_same_file(tmp_path):
    write_files(tmp_path, {"commands/aux.md": "a"})
    assert list_tracked_files(["commands/"], tmp_path, windows=False) == ["commands/aux.md"]
    assert names_windows_cannot_hold(["commands/"], tmp_path, windows=False) == []


def test_a_version_saved_on_windows_opens_there_and_names_what_it_left_out(monkeypatch):
    cfg = {"storage": "local", "tracked": ["commands/"]}
    write_files(claude_dir(), {"commands/aux.md": "a", "commands/keep.md": "k"})
    provider = MemoryProvider()
    result = core.push("one", cfg, provider, windows=True)
    assert result["not_saved"] == ["commands/aux.md"] and result["file_count"] == 1
    monkeypatch.setattr(snapshot_names, "running_on_windows", lambda: True)
    prepared = core.prepare_pull(1, cfg, provider)
    assert sorted(prepared.contents.stored_files) == ["commands/keep.md"]


def test_save_says_what_it_left_out_in_one_line_per_file(capsys, monkeypatch):
    monkeypatch.setattr(output.console, "width", 300)
    output.print_push_result({
        "id": 3, "timestamp": "2026-11-30T10:00:00Z", "file_count": 1, "size_bytes": 1024,
        "encrypted": True, "not_saved": ["commands/aux.md", "con.txt"],
    })
    lines = capsys.readouterr().out.splitlines()
    assert "  Not saved: commands/aux.md, Windows cannot hold this name in a version." in lines
    assert "  Not saved: con.txt, Windows cannot hold this name in a version." in lines
