"""A delete is judged by where it lands, the way a write is.

The checker's scenario: with a tracked root that is a symlink,
``skills -> plugins/marketplaces/acme/skills``, ``restore --exact`` held
back the write and deleted ``plugins/marketplaces/acme/skills/b.md``; with
``notes -> debug`` it deleted ``debug/latest`` and ``debug/other.txt``. The
gate only checked the name (``skills/b.md``, ``notes/latest``).
"""

import os
import sys

import pytest

from claude_cfg import core
from claude_cfg.cli import output
from claude_cfg.paths import claude_dir
from claude_cfg.restore_writer import SafeDeleter
from tests.memory_provider import MemoryProvider
from tests.sync_helpers import push_from_other_machine, read_tree, write_files

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="creating symlinks needs extra rights")

CLONE = "plugins/marketplaces/acme/skills"


def version_with(root: str, files: dict[str, str]) -> MemoryProvider:
    """A provider holding one version of ``root`` from another computer."""
    other = claude_dir().parent / "other-claude"
    write_files(other, files)
    provider = MemoryProvider()
    push_from_other_machine(provider, other, [root], "A")
    return provider


def test_an_exact_restore_does_not_delete_through_a_root_linked_into_an_excluded_folder():
    cfg = {"storage": "local", "tracked": ["skills/"]}
    write_files(claude_dir(), {f"{CLONE}/a.md": "plugin a", f"{CLONE}/b.md": "plugin b"})
    provider = version_with("skills/", {"skills/a.md": "from version"})
    os.symlink(claude_dir() / CLONE, claude_dir() / "skills")
    result = core.pull(1, cfg, provider, exact=True)
    assert result["deleted"] == 0
    assert result["refused_deletes"] == ["skills/b.md"]
    assert result["refused_delete_reasons"] == {
        "skills/b.md": f"it leads to {CLONE}/b.md, which is never saved or restored"
    }
    assert read_tree(claude_dir() / CLONE) == {"a.md": b"plugin a", "b.md": b"plugin b"}


def test_an_exact_restore_does_not_delete_through_a_root_linked_into_a_denied_folder():
    cfg = {"storage": "local", "tracked": ["notes/"]}
    write_files(claude_dir(), {"debug/latest": "live", "debug/other.txt": "live"})
    provider = version_with("notes/", {"notes/a.txt": "from version"})
    os.symlink(claude_dir() / "debug", claude_dir() / "notes")
    result = core.pull(1, cfg, provider, exact=True)
    assert sorted(result["refused_deletes"]) == ["notes/latest", "notes/other.txt"]
    assert result["refused_delete_reasons"]["notes/latest"] == (
        "it leads to debug/latest, which is never deleted through a symlink"
    )
    assert sorted(read_tree(claude_dir() / "debug")) == ["latest", "other.txt"]


def test_the_restore_output_names_where_a_refused_delete_leads(capsys, monkeypatch):
    monkeypatch.setattr(output.console, "width", 300)
    cfg = {"storage": "local", "tracked": ["notes/"]}
    write_files(claude_dir(), {"debug/latest": "live"})
    provider = version_with("notes/", {"notes/a.txt": "from version"})
    os.symlink(claude_dir() / "debug", claude_dir() / "notes")
    output.print_restore_result(core.pull(1, cfg, provider, exact=True))
    lines = capsys.readouterr().out.splitlines()
    assert ("  Did not delete notes/latest, it leads to debug/latest, which is never deleted "
            "through a symlink.") in lines


def test_a_delete_through_a_symlink_onto_an_ordinary_place_still_works():
    cfg = {"storage": "local", "tracked": ["skills/"]}
    write_files(claude_dir(), {"my-skills/a.md": "mine a", "my-skills/b.md": "mine b"})
    provider = version_with("skills/", {"skills/a.md": "from version"})
    os.symlink(claude_dir() / "my-skills", claude_dir() / "skills")
    result = core.pull(1, cfg, provider, exact=True)
    assert result["deleted"] == 1 and result["refused_deletes"] == []
    assert read_tree(claude_dir() / "my-skills") == {"a.md": b"from version"}


def test_a_file_that_is_itself_a_symlink_is_removed_not_its_target(tmp_path):
    write_files(tmp_path, {"debug/latest": "live", "notes/keep.md": "x"})
    os.symlink(tmp_path / "debug" / "latest", tmp_path / "notes" / "latest")
    assert SafeDeleter(tmp_path, ["notes"]).delete("notes/latest")
    assert not (tmp_path / "notes" / "latest").is_symlink()
    assert (tmp_path / "debug" / "latest").read_text() == "live"
