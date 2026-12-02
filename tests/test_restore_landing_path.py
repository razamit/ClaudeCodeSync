"""A restore judges where a member really lands, the way save judges the
file a reference resolves to.

The reviewer's scenarios: the version holds ``notes.md``, and on this
computer ``notes.md`` is a symlink to ``history.jsonl``, so the restore
wrote the old notes over the live history. And on Windows, where ``\\``
also separates folders, ``debug\\x.md`` passed the deny list and the
policy, which split names on ``/`` only, and would land in ``debug/``.
"""

import os
import sys

import pytest

from claude_cfg import core
from claude_cfg.file_references import is_allowed_for_reference, is_denied_for_reference
from claude_cfg.paths import claude_dir
from claude_cfg.restore_member_policy import NOT_LISTED_REASON, RestoreMemberPolicy
from claude_cfg.snapshot import check_member_name
from claude_cfg.snapshot_contents import SnapshotContents
from tests.memory_provider import MemoryProvider
from tests.sync_helpers import push_from_other_machine, write_files

CFG = {"storage": "local", "tracked": ["settings.json"]}
needs_symlinks = pytest.mark.skipif(sys.platform == "win32", reason="creating symlinks needs extra rights")


def version_with_notes_then_symlink_onto(target_name: str):
    provider = MemoryProvider()
    write_files(claude_dir(), {"settings.json": '{"v": 1}', "notes.md": "old notes"})
    push_from_other_machine(provider, claude_dir(), ["settings.json", "notes.md"], "A")
    (claude_dir() / "notes.md").unlink()
    write_files(claude_dir(), {target_name: "live"})
    os.symlink(claude_dir() / target_name, claude_dir() / "notes.md")
    return provider


@needs_symlinks
def test_a_symlink_onto_live_history_is_left_untouched():
    provider = version_with_notes_then_symlink_onto("history.jsonl")
    reason = "left untouched, it leads to history.jsonl, which a restore writes only under its own name"
    assert core.prepare_pull(1, CFG, provider).plan.left_untouched == {"notes.md": reason}
    core.pull(1, CFG, provider)
    assert (claude_dir() / "history.jsonl").read_text() == "live"


@needs_symlinks
def test_the_rule_holds_even_when_this_computer_tracks_the_name():
    provider = version_with_notes_then_symlink_onto("stats-cache.json")
    cfg = {"storage": "local", "tracked": ["settings.json", "notes.md"]}
    core.pull(1, cfg, provider)
    assert (claude_dir() / "stats-cache.json").read_text() == "live"


@needs_symlinks
def test_a_symlink_onto_an_allowed_file_is_still_written_through():
    provider = version_with_notes_then_symlink_onto("real-notes.md")
    core.pull(1, CFG, provider)
    assert (claude_dir() / "real-notes.md").read_text() == "old notes"


def test_backslash_splits_for_the_deny_list_on_windows_only():
    name = "debug\\x.md"
    check_member_name(name, windows=True)
    assert is_denied_for_reference(name, windows=True)
    assert not is_denied_for_reference(name, windows=False)
    assert is_allowed_for_reference("hooks\\tool.conf", windows=True)
    assert not is_allowed_for_reference("hooks\\tool.conf", windows=False)


def test_the_policy_splits_names_the_way_the_platform_will():
    contents = SnapshotContents(
        manifest={"schema_version": 4, "tracked": ["settings.json", "notes/"]},
        stored_files={"debug\\x.md": b"x", "notes\\todo.txt": b"x"},
    )
    policy = RestoreMemberPolicy(["settings.json"])
    assert policy.skip_reason("debug\\x.md", contents, windows=True) == NOT_LISTED_REASON
    assert policy.skip_reason("notes\\todo.txt", contents, windows=True) is None
    # On macOS and Linux the backslash is part of one top-level name.
    assert policy.skip_reason("debug\\x.md", contents, windows=False) is None
