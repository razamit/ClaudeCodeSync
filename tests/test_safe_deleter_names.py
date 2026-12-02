"""The gate that decides what undo and an exact restore may delete.

It now accepts every name restore itself writes (a backslash or a trailing
space in a name on macOS and Linux), and still refuses every name it
refused for a real reason: absolute, ``..``, an empty or ``.`` part,
outside the folder, outside the tracked roots, or excluded.
"""

import os
import sys

import pytest

from claude_cfg.restore_writer import SafeDeleter
from tests.sync_helpers import write_files

needs_posix_names = pytest.mark.skipif(sys.platform == "win32", reason="Windows cannot hold these names")


@pytest.fixture
def target(tmp_path):
    folder = tmp_path / ".claude"
    write_files(folder, {"commands/x.md": "x", "x.md": "x", "other/x.md": "x",
                         "commands/.credentials.json": "{}", "commands/node_modules/x.md": "x"})
    return folder


@needs_posix_names
@pytest.mark.parametrize("name", ["commands/note\\", "commands/a\\b.md", "commands/trailing space.md ",
                                  "commands/ leading.md", "commands/..a"])
def test_names_restore_writes_may_be_deleted(target, name):
    write_files(target, {name: "x"})
    deleter = SafeDeleter(target, ["commands"], windows=False)
    assert deleter.delete(name)
    assert not (target / name).exists()


@pytest.mark.parametrize("name", [
    "/commands/x.md", "/etc/hosts", "commands/../x.md",
    "../.claude/commands/x.md", "", ".", "commands//x.md", "commands/./x.md", "./commands/x.md",
    "commands/x.md/", "C:/commands/x.md", "c:x.md",
])
def test_names_not_in_normal_form_are_refused(target, name):
    assert not SafeDeleter(target, ["commands", "x.md"], windows=False).may_delete(name)


@pytest.mark.parametrize("name", ["commands\\..\\x.md", "\\commands\\x.md", "commands\\\\x.md",
                                  "commands\\.\\x.md", "C:\\commands\\x.md"])
def test_backslash_forms_are_refused_on_windows(target, name):
    assert not SafeDeleter(target, ["commands"], windows=True).may_delete(name)


def test_a_backslash_name_on_windows_is_judged_as_the_path_it_splits_into(target):
    deleter = SafeDeleter(target, ["commands"], windows=True)
    assert not deleter.may_delete("other\\x.md")
    assert not deleter.may_delete("commands\\node_modules\\x.md")


def test_a_file_outside_the_tracked_roots_is_refused(target):
    assert not SafeDeleter(target, ["commands"]).may_delete("other/x.md")


@pytest.mark.parametrize("name", ["commands/.credentials.json", "commands/node_modules/x.md"])
def test_an_excluded_file_is_refused(target, name):
    assert not SafeDeleter(target, ["commands"]).may_delete(name)
    assert (target / name).exists()


@pytest.mark.skipif(sys.platform == "win32", reason="creating symlinks needs extra rights")
def test_a_file_behind_a_symlink_out_of_the_folder_is_refused(target, tmp_path):
    write_files(tmp_path / "outside", {"x.md": "keep"})
    os.symlink(tmp_path / "outside", target / "commands" / "linked")
    assert not SafeDeleter(target, ["commands"]).may_delete("commands/linked/x.md")
    assert (tmp_path / "outside" / "x.md").read_text() == "keep"
