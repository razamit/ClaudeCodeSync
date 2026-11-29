"""Snapshot member names must already be in normal form, and no write may
land on an excluded path, however the name or a symlink spells it."""

import os
import sys

import pytest

from claude_cfg import core
from claude_cfg import snapshot as snap
from claude_cfg.errors import UnsafeSnapshotEntryError
from claude_cfg.paths import claude_dir
from claude_cfg.restore_writer import resolve_inside
from claude_cfg.snapshot_contents import SnapshotContents
from tests.memory_provider import MemoryProvider
from tests.sync_helpers import build_v3_zip, store_raw_zip, write_files

CFG = {"storage": "local", "tracked": ["CLAUDE.md", "skills/", "plugins/"]}

PLANTED_NAMES = [
    "./projects/planted.jsonl",
    "./plugins/data/config-history/venv-1/planted.py",
    "./statsig/planted",
    "skills//synced/planted.md",
    "skills/./synced/planted.md",
    "skills/demo/./SKILL.md",
    "skills\\.\\synced\\planted.md",
]


@pytest.mark.parametrize("member_name", PLANTED_NAMES)
def test_member_name_not_in_normal_form_is_refused(member_name):
    # A backslash separates folders only on Windows, so the last planted name
    # is checked the way Windows reads it (tests/test_awkward_file_names.py
    # covers the same name on macOS and Linux, where it is one file name).
    with pytest.raises(UnsafeSnapshotEntryError):
        snap.check_member_name(member_name, windows=True)
    if "\\" not in member_name:
        with pytest.raises(UnsafeSnapshotEntryError):
            snap.check_member_name(member_name, windows=False)


@pytest.mark.parametrize("member_name", [
    "CLAUDE.md",
    "skills/demo/SKILL.md",
    "_external/claude.json/mcpServers.json",
    "skills/name with spaces.md",
    "skills/trailing space .md",
])
def test_member_name_in_normal_form_is_accepted(member_name):
    snap.check_member_name(member_name)


def test_snapshot_with_a_planted_dot_member_cannot_be_opened():
    zip_bytes = build_v3_zip({"CLAUDE.md": "x", "./projects/planted.jsonl": "x"})
    with pytest.raises(UnsafeSnapshotEntryError):
        SnapshotContents.from_zip(zip_bytes)


def test_restore_of_planted_members_writes_nothing_at_all():
    provider = MemoryProvider()
    write_files(claude_dir(), {"CLAUDE.md": "mine"})
    planted = {name: "planted" for name in PLANTED_NAMES[:4]}
    store_raw_zip(provider, build_v3_zip({"CLAUDE.md": "theirs", **planted}))
    with pytest.raises(UnsafeSnapshotEntryError):
        core.pull(1, CFG, provider)
    assert (claude_dir() / "CLAUDE.md").read_text() == "mine"
    assert not (claude_dir() / "projects").exists()
    assert not (claude_dir() / "statsig").exists()
    assert not (claude_dir() / "skills" / "synced").exists()
    assert not (claude_dir() / "plugins" / "data").exists()


def test_resolve_inside_refuses_an_excluded_destination(tmp_path):
    target = tmp_path / ".claude"
    target.mkdir()
    with pytest.raises(UnsafeSnapshotEntryError):
        resolve_inside(target, target.resolve(), "projects/planted.jsonl")


@pytest.mark.skipif(sys.platform == "win32", reason="creating symlinks needs extra rights on Windows")
def test_resolve_inside_refuses_a_symlink_that_leads_into_an_excluded_folder(tmp_path):
    target = tmp_path / ".claude"
    (target / "projects").mkdir(parents=True)
    (target / "skills").mkdir()
    os.symlink(target / "projects", target / "skills" / "link")
    with pytest.raises(UnsafeSnapshotEntryError):
        resolve_inside(target, target.resolve(), "skills/link/planted.jsonl")
    assert not (target / "projects" / "planted.jsonl").exists()


def test_resolve_inside_still_allows_a_tracked_destination(tmp_path):
    target = tmp_path / ".claude"
    target.mkdir()
    destination = resolve_inside(target, target.resolve(), "skills/demo/SKILL.md")
    assert destination == target.resolve() / "skills" / "demo" / "SKILL.md"
