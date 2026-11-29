"""The delete gate refuses a delete that lands outside the Claude folder.

The checker's scenario: ``skills -> <outside>/dotfiles-skills`` holding
``shared.md -> ~/.claude/keep.md``. The file resolves inside the Claude
folder, so ``restore --exact`` held back the write but deleted
``dotfiles-skills/shared.md``, outside it: the landing check returned None
for any landing outside the folder.
"""

import os
import sys

import pytest

from claude_cfg import core
from claude_cfg.delete_gate import LEADS_OUTSIDE_REASON
from claude_cfg.paths import claude_dir
from claude_cfg.restore_writer import SafeDeleter
from tests.memory_provider import MemoryProvider
from tests.sync_helpers import push_from_other_machine, read_tree, write_files

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="creating symlinks needs extra rights")


def skills_linked_outside(tmp_path):
    """``skills`` leads to a folder outside the Claude folder, which holds a
    link back to ``keep.md`` inside it."""
    outside = tmp_path / "dotfiles-skills"
    outside.mkdir()
    write_files(claude_dir(), {"keep.md": "inside"})
    os.symlink(claude_dir() / "keep.md", outside / "shared.md")
    os.symlink(outside, claude_dir() / "skills")
    other = claude_dir().parent / "other-claude"
    write_files(other, {"skills/a.md": "from version"})
    provider = MemoryProvider()
    push_from_other_machine(provider, other, ["skills/"], "A")
    return outside, provider


def test_an_exact_restore_does_not_delete_a_file_outside_the_claude_folder(tmp_path):
    outside, provider = skills_linked_outside(tmp_path)
    cfg = {"storage": "local", "tracked": ["skills/"]}
    prepared = core.prepare_pull(1, cfg, provider, exact=True)
    assert prepared.plan.to_delete == []
    assert prepared.plan.refused_deletes == {"skills/shared.md": LEADS_OUTSIDE_REASON}
    result = core.apply_pull(prepared, cfg)
    assert result["deleted"] == 0
    assert result["refused_delete_reasons"] == {"skills/shared.md": LEADS_OUTSIDE_REASON}
    assert (outside / "shared.md").is_symlink()
    assert (claude_dir() / "keep.md").read_text() == "inside"


def test_the_gate_names_the_outside_landing(tmp_path):
    outside, _ = skills_linked_outside(tmp_path)
    deleter = SafeDeleter(claude_dir(), ["skills"])
    assert deleter.delete_or_explain("skills/shared.md") == "it leads outside the Claude folder"
    assert (outside / "shared.md").is_symlink()


def test_a_claude_folder_that_is_itself_a_symlink_still_deletes(tmp_path):
    real = tmp_path / "real-claude"
    write_files(real, {"commands/a.md": "a", "commands/extra.md": "x"})
    linked = tmp_path / "linked-claude"
    os.symlink(real, linked)
    assert SafeDeleter(linked, ["commands"]).delete_or_explain("commands/extra.md") is None
    assert read_tree(real / "commands") == {"a.md": b"a"}


def test_a_file_with_a_denied_name_under_its_own_name_can_be_deleted(tmp_path):
    write_files(tmp_path, {"notes/log.jsonl": "j", "notes/.env": "e", "notes/keep.md": "k"})
    deleter = SafeDeleter(tmp_path, ["notes"])
    assert deleter.refusal_before_applying("notes/log.jsonl") is None
    assert deleter.delete("notes/log.jsonl")
    assert deleter.delete("notes/.env")
    assert read_tree(tmp_path / "notes") == {"keep.md": b"k"}
