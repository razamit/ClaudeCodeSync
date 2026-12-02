"""Setting up a new computer from another computer's history restores what
that computer tracked, while a file a reference captured is still judged.

The reviewer's scenario: machine A tracks ``settings.json``, ``notes/``,
``keybindings.json`` and ``themes/``; machine B's list is only
``["settings.json"]``. Restoring A's version on B left ``notes/todo.txt``,
``keybindings.json`` and ``themes/mine.json`` untouched, with a reason about
scripts and Markdown files that did not apply to them.
"""

import pytest

from claude_cfg import core
from claude_cfg.paths import claude_dir
from claude_cfg.restore_member_policy import (
    NOT_LISTED_REASON,
    NOT_TRACKED_REASON,
    RestoreMemberPolicy,
    granting_folder_roots,
)
from claude_cfg.snapshot_contents import SnapshotContents
from tests.memory_provider import MemoryProvider
from claude_cfg.config import DEFAULT_TRACKED
from tests.sync_helpers import (
    push_from_other_machine,
    store_raw_zip,
    write_files,
    zip_as_released_0_2_0_wrote_it,
    zip_from_an_earlier_build,
)

CFG = {"storage": "local", "tracked": ["settings.json"]}


def contents_with(files: dict[str, str], tracked):
    return SnapshotContents(
        manifest={"schema_version": 4, "tracked": tracked},
        stored_files={name: text.encode() for name, text in files.items()},
    )


def test_another_computers_tracked_folders_and_default_entries_are_restored():
    provider = MemoryProvider()
    write_files(claude_dir(), {
        "settings.json": '{"v": 1}', "notes/todo.txt": "from machine A",
        "keybindings.json": '{"a": 1}', "themes/mine.json": "{}",
    })
    push_from_other_machine(
        provider, claude_dir(), ["settings.json", "notes/", "keybindings.json", "themes/"], "A")
    for name in ("notes/todo.txt", "keybindings.json", "themes/mine.json"):
        (claude_dir() / name).unlink()
    plan = core.prepare_pull(1, CFG, provider).plan
    assert plan.left_untouched == {}
    assert sorted(plan.to_create) == ["keybindings.json", "notes/todo.txt", "themes/mine.json"]
    core.pull(1, CFG, provider)
    assert (claude_dir() / "notes/todo.txt").read_text() == "from machine A"


def test_a_folder_root_without_a_trailing_slash_still_counts():
    contents = contents_with({"notes/todo.txt": "x"}, ["settings.json", "notes"])
    assert RestoreMemberPolicy(["settings.json"]).skip_reason("notes/todo.txt", contents) is None


def test_a_single_file_root_does_not_let_its_file_through():
    contents = contents_with({"notes.txt": "x"}, ["settings.json", "notes.txt"])
    reason = RestoreMemberPolicy(["settings.json"]).skip_reason("notes.txt", contents)
    assert reason == NOT_TRACKED_REASON


def test_the_deny_list_wins_inside_a_tracked_folder_and_a_default_entry():
    files = {"notes/events.jsonl": "x", "skills/demo/.env": "SECRET=1",
             "notes/ok.txt": "x"}
    contents = contents_with(files, ["settings.json", "notes/"])
    policy = RestoreMemberPolicy(["settings.json"])
    assert policy.skip_reason("notes/ok.txt", contents) is None
    for name in ("notes/events.jsonl", "skills/demo/.env"):
        assert policy.skip_reason(name, contents) == NOT_LISTED_REASON, name


def test_this_computers_own_list_still_restores_any_file():
    contents = contents_with({"notes/events.jsonl": "x"}, ["settings.json", "notes/"])
    assert RestoreMemberPolicy(["notes/"]).skip_reason("notes/events.jsonl", contents) is None


@pytest.mark.parametrize("unsafe_root", ["", ".", "./", "/", "/abs/notes/", "../notes/", "notes/../..",
                                         "C:/notes/", "debug/", "Debug", "sessions/x/"])
def test_an_unsafe_or_denied_manifest_root_grants_nothing(unsafe_root):
    assert granting_folder_roots([unsafe_root]) == []


def test_a_manifest_root_of_the_whole_folder_grants_nothing():
    contents = contents_with({"stuff/a.txt": "x"}, [".", "./", "/", "", "../.claude/"])
    reason = RestoreMemberPolicy(["settings.json"]).skip_reason("stuff/a.txt", contents)
    assert reason == NOT_LISTED_REASON


def test_reasons_tell_a_reference_capture_from_a_file_no_list_names():
    provider = MemoryProvider()
    files = {"settings.json": '{"v": 1}', "history.jsonl": "old", "notes/events.jsonl": "old",
             "extra/data.txt": "old"}
    store_raw_zip(provider, zip_from_an_earlier_build(files, ["settings.json", "history.jsonl", "notes/"]))
    plan = core.prepare_pull(1, CFG, provider).plan
    assert plan.left_untouched == {
        "history.jsonl": NOT_TRACKED_REASON,
        "notes/events.jsonl": NOT_LISTED_REASON,
        "extra/data.txt": NOT_LISTED_REASON,
    }


def test_a_snapshot_without_a_tracked_list_uses_the_plain_reason():
    contents = SnapshotContents(manifest={"schema_version": 3}, stored_files={"notes.txt": b"x"})
    assert RestoreMemberPolicy(["settings.json"]).skip_reason("notes.txt", contents) == NOT_LISTED_REASON


def test_a_version_saved_by_the_released_0_2_0_restores_what_its_rules_allow():
    """0.2.0 wrote schema 3 with no tracked list, and it captured referenced
    files too, so nothing tells its custom folders from reference captures.
    With this computer's default list, a custom folder or file is held back
    and scripts, tooling folders and default entries are written."""
    provider = MemoryProvider()
    files = {"settings.json": "{}", "notes/todo.txt": "custom folder", "notes.txt": "custom file",
             "statusline": "#!/bin/sh", "hooks/a.sh": "#!/bin/sh", "keybindings.json": "{}",
             "themes/x.json": "{}"}
    store_raw_zip(provider, zip_as_released_0_2_0_wrote_it(files))
    cfg = {"storage": "local", "tracked": list(DEFAULT_TRACKED)}
    plan = core.prepare_pull(1, cfg, provider).plan
    assert plan.left_untouched == {"notes/todo.txt": NOT_LISTED_REASON, "notes.txt": NOT_LISTED_REASON}
    assert sorted(plan.to_create) == [
        "hooks/a.sh", "keybindings.json", "settings.json", "statusline", "themes/x.json",
    ]
