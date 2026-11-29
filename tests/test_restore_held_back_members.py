"""Members a restore must not write are left untouched with a reason, and the
rest of the restore goes ahead.

Two verifier scenarios:

* ``agents/helper.md`` is a symlink into a plugin's marketplace clone, which
  the exclusion filter excludes. The preview listed it as an overwrite and
  then the real restore refused everything, ``commands/a.md`` included.
* A snapshot made by an earlier build holds ``history.jsonl`` and
  ``stats-cache.json`` because a permission rule named them. The new code
  still restored them over the live files.
"""

import os
import sys

import pytest
from typer.testing import CliRunner

from claude_cfg import config as cfg_mod
from claude_cfg import core
from claude_cfg.autosave_setup import detect_local_changes
from claude_cfg.cli import app, output
from claude_cfg.default_history import load_or_create_config
from claude_cfg.paths import claude_dir, history_dir
from claude_cfg.providers.local import LocalProvider
from claude_cfg.restore_member_policy import NOT_TRACKED_REASON
from tests.memory_provider import MemoryProvider
from tests.sync_helpers import push_from_other_machine, write_files

runner = CliRunner()
MARKETPLACE_FILE = "plugins/marketplaces/acme/agents/helper.md"


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 300)


def invoke(*args, expected_exit=0):
    result = runner.invoke(app, list(args))
    assert result.exit_code == expected_exit, result.output
    return " ".join(result.output.split())


@pytest.fixture
def symlinked_agent(isolated_home):
    """Version 1 holds agents/helper.md through a symlink into a marketplace clone."""
    cfg_mod.save({
        "storage": "local", "tracked": ["agents/", "commands/"],
        "local": {"path": str(isolated_home / "store")},
    })
    write_files(claude_dir(), {MARKETPLACE_FILE: "plugin v1", "commands/a.md": "a v1"})
    (claude_dir() / "agents").mkdir()
    os.symlink(claude_dir() / MARKETPLACE_FILE, claude_dir() / "agents" / "helper.md")
    invoke("save", "one")
    write_files(claude_dir(), {MARKETPLACE_FILE: "plugin v2", "commands/a.md": "a v2"})


@pytest.mark.skipif(sys.platform == "win32", reason="creating symlinks needs extra rights on Windows")
def test_symlink_into_an_excluded_folder_is_left_untouched_everywhere(symlinked_agent):
    reason = f"left untouched, it leads to {MARKETPLACE_FILE}, which is never saved or restored"
    for preview in (invoke("restore", "--dry-run", "--point", "1"), invoke("diff", "--point", "1")):
        assert f"agents/helper.md: {reason}" in preview
        assert "~ commands/a.md" in preview and "~ agents/helper.md" not in preview
    restored = invoke("restore", "--point", "1")
    assert f"agents/helper.md: {reason}" in restored
    assert (claude_dir() / "commands/a.md").read_text() == "a v1"
    assert (claude_dir() / MARKETPLACE_FILE).read_text() == "plugin v2"


def snapshot_from_an_earlier_build(provider):
    """What an earlier build saved when a deny rule named history and stats."""
    write_files(claude_dir(), {
        "settings.json": '{"v": 1}', "history.jsonl": "old prompts", "stats-cache.json": "old",
        "hooks/notify.sh": "#!/bin/sh", "tools/check": "#!/bin/sh", "notes.txt": "old notes",
    })
    os.chmod(claude_dir() / "tools/check", 0o755)
    tracked = ["settings.json", "history.jsonl", "stats-cache.json", "hooks/notify.sh",
               "tools/check", "notes.txt"]
    push_from_other_machine(provider, claude_dir(), tracked, "earlier build")
    write_files(claude_dir(), {
        "settings.json": '{"v": 2}', "history.jsonl": "live prompts", "stats-cache.json": "live",
        "hooks/notify.sh": "#!/bin/sh\n# edited", "tools/check": "#!/bin/sh\n# edited",
        "notes.txt": "live notes",
    })


CFG = {"storage": "local", "tracked": ["settings.json"]}


def test_files_a_reference_could_not_add_today_are_left_untouched():
    provider = MemoryProvider()
    snapshot_from_an_earlier_build(provider)
    plan = core.prepare_pull(1, CFG, provider).plan
    held_back = ["history.jsonl", "stats-cache.json", "notes.txt"]
    expected = ["hooks/notify.sh", "settings.json"]
    # Windows stores no execute bit, so there the extensionless script is held back too.
    (held_back if sys.platform == "win32" else expected).append("tools/check")
    assert plan.left_untouched == {name: NOT_TRACKED_REASON for name in held_back}
    assert sorted(plan.to_overwrite) == sorted(expected)
    core.pull(1, CFG, provider)
    assert (claude_dir() / "history.jsonl").read_text() == "live prompts"
    assert (claude_dir() / "stats-cache.json").read_text() == "live"
    assert (claude_dir() / "settings.json").read_text() == '{"v": 1}'


def test_a_configured_root_still_restores_such_a_file():
    provider = MemoryProvider()
    snapshot_from_an_earlier_build(provider)
    cfg = {"storage": "local", "tracked": ["settings.json", "notes.txt"]}
    core.pull(1, cfg, provider)
    assert (claude_dir() / "notes.txt").read_text() == "old notes"
    assert (claude_dir() / "history.jsonl").read_text() == "live prompts"


def test_dry_run_names_the_reason(isolated_home):
    cfg_mod.save({**CFG, "local": {"path": str(isolated_home / "store")}})
    from claude_cfg.providers import get_provider

    snapshot_from_an_earlier_build(get_provider(cfg_mod.load()))
    preview = invoke("restore", "--dry-run", "--point", "1")
    assert f"history.jsonl: {NOT_TRACKED_REASON}" in preview
    assert "~ history.jsonl" not in preview


def test_first_save_after_the_upgrade_names_only_what_it_saves():
    old_cfg = {"storage": "local", "tracked": ["settings.json", "history.jsonl"]}
    write_files(claude_dir(), {"settings.json": '{"v": 1}', "history.jsonl": "old"})
    core.push("earlier build", old_cfg, MemoryProvider())
    write_files(claude_dir(), {"settings.json": '{"v": 2}', "history.jsonl": "new"})
    report = detect_local_changes(CFG)
    assert report.changed_paths == ["settings.json"]


def test_unchanged_held_back_file_alone_does_not_ask_for_a_save():
    old_cfg = {"storage": "local", "tracked": ["settings.json", "history.jsonl"]}
    write_files(claude_dir(), {"settings.json": '{"v": 1}', "history.jsonl": "old"})
    core.push("earlier build", old_cfg, MemoryProvider())
    write_files(claude_dir(), {"history.jsonl": "new"})
    assert not detect_local_changes(CFG).needs_save


def _other_computer_history(tmp_path):
    """Another computer's subfolder whose one version holds files a reference
    could not add today, such as its prompt history."""
    source = tmp_path / "other-claude"
    write_files(source, {
        "settings.json": '{"other": 1}', "history.jsonl": "OTHER COMPUTER PROMPTS",
        "stats-cache.json": "other stats", "notes.txt": "other notes",
    })
    folder = tmp_path / "drive" / "laptop-aaaaaa"
    tracked = ["settings.json", "history.jsonl", "stats-cache.json", "notes.txt"]
    push_from_other_machine(LocalProvider({"local": {"path": str(folder)}}), source, tracked, "old build")
    return folder


def test_restore_from_another_history_holds_back_the_same_members(isolated_home, tmp_path):
    folder = _other_computer_history(tmp_path)
    write_files(claude_dir(), {"settings.json": '{"mine": 1}', "history.jsonl": "MY LIVE PROMPTS"})
    preview = invoke("diff", "--from", str(folder))
    assert f"history.jsonl: {NOT_TRACKED_REASON}" in preview
    restored = invoke("restore", "--from", str(folder))
    assert f"history.jsonl: {NOT_TRACKED_REASON}" in restored
    assert (claude_dir() / "history.jsonl").read_text() == "MY LIVE PROMPTS"
    assert not (claude_dir() / "stats-cache.json").exists() and not (claude_dir() / "notes.txt").exists()
    assert (claude_dir() / "settings.json").read_text() == '{"other": 1}'


def test_the_same_version_in_this_computers_own_history_is_held_back_too(isolated_home, tmp_path):
    """The control: the normal restore path already held these back."""
    load_or_create_config()
    source = tmp_path / "other-claude"
    write_files(source, {"settings.json": '{"other": 1}', "history.jsonl": "OTHER COMPUTER PROMPTS"})
    provider = LocalProvider({"local": {"path": str(history_dir())}})
    push_from_other_machine(provider, source, ["settings.json", "history.jsonl"], "old build")
    write_files(claude_dir(), {"settings.json": '{"mine": 1}', "history.jsonl": "MY LIVE PROMPTS"})
    invoke("restore")
    assert (claude_dir() / "history.jsonl").read_text() == "MY LIVE PROMPTS"
    assert (claude_dir() / "settings.json").read_text() == '{"other": 1}'
