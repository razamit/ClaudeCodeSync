"""Which files a reference in a tracked file may add to a snapshot.

A path named in a permission rule is being fenced off, not asked to be
saved, and a reference never adds history, caches, logs, machine state or
anything the exclusion filter excludes.
"""

import io
import json
import zipfile

import pytest

from claude_cfg import core
from claude_cfg.file_references import may_add_by_reference
from claude_cfg.paths import claude_dir
from claude_cfg.tracked_files import expand_referenced_files
from tests.memory_provider import MemoryProvider
from tests.sync_helpers import write_files


def settings_with(permissions: dict, **extra) -> str:
    return json.dumps({"permissions": permissions, **extra})


def test_permission_rules_never_add_files(tmp_path):
    write_files(tmp_path, {
        "settings.json": settings_with({
            "deny": ["Read(~/.claude/history.jsonl)", "Read(~/.claude/stats-cache.json)",
                     "Read(~/.claude/private/notes.md)"],
            "allow": ["Read(~/.claude/allowed/notes.md)"],
            "ask": ["Edit(~/.claude/asked.md)"],
        }),
        "history.jsonl": "{}", "stats-cache.json": "{}",
        "private/notes.md": "x", "allowed/notes.md": "x", "asked.md": "x",
    })
    assert expand_referenced_files(["settings.json"], tmp_path) == ["settings.json"]


def test_hook_and_status_line_scripts_are_still_added(tmp_path):
    write_files(tmp_path, {
        "settings.json": settings_with(
            {"deny": ["Read(~/.claude/hooks/done.sh)"]},
            hooks={"Stop": [{"hooks": [{"command": "~/.claude/hooks/done.sh"}]}]},
            statusLine={"command": "python ~/.claude/statusline-command.py"},
        ),
        "hooks/done.sh": "#!/bin/sh", "statusline-command.py": "# script",
    })
    result = expand_referenced_files(["settings.json"], tmp_path)
    assert result == ["settings.json", "hooks/done.sh", "statusline-command.py"]


def test_claude_md_reference_to_a_template_is_still_added(tmp_path):
    write_files(tmp_path, {
        "CLAUDE.md": "Write a handoff from `~/.claude/handoffs/TEMPLATE.md`.",
        "handoffs/TEMPLATE.md": "# template",
    })
    assert "handoffs/TEMPLATE.md" in expand_referenced_files(["CLAUDE.md"], tmp_path)


@pytest.mark.parametrize("blocked", [
    "history.jsonl", "History.JSONL", "sessions/today.jsonl", "stats-cache.json",
    "settings.local.json", ".claude.json", ".claude.json.backup.1700000000", "debug.log",
    "projects/demo/session.jsonl", "todos/list.json", "statsig/cache",
    "plugins/data/config-history/state.json", "skills/synced/x.md",
])
def test_a_reference_never_adds_a_blocked_file(tmp_path, blocked):
    write_files(tmp_path, {
        "CLAUDE.md": f"See ~/.claude/{blocked} for details.",
        blocked: "x",
    })
    assert expand_referenced_files(["CLAUDE.md"], tmp_path) == ["CLAUDE.md"]
    assert not may_add_by_reference(blocked)


def test_settings_that_is_not_valid_json_is_scanned_as_text(tmp_path):
    """Half-edited settings still bring their scripts, but the blocked list holds."""
    write_files(tmp_path, {
        "settings.json": '{"hooks": "~/.claude/hooks/done.sh", "deny": "~/.claude/history.jsonl",',
        "hooks/done.sh": "#!/bin/sh", "history.jsonl": "{}",
    })
    result = expand_referenced_files(["settings.json"], tmp_path)
    assert result == ["settings.json", "hooks/done.sh"]


def test_save_leaves_out_files_named_only_in_permission_rules():
    write_files(claude_dir(), {
        "CLAUDE.md": "# mine",
        "settings.json": settings_with({"deny": [
            "Read(~/.claude/history.jsonl)", "Read(~/.claude/stats-cache.json)",
            "Read(~/.claude/.credentials.json)",
        ]}),
        "history.jsonl": "{}", "stats-cache.json": "{}", ".credentials.json": "{}",
    })
    provider = MemoryProvider()
    core.push("one", {"storage": "local", "tracked": ["CLAUDE.md", "settings.json"]}, provider)
    key = next(k for k in provider.list_keys() if k.endswith(".zip"))
    names = zipfile.ZipFile(io.BytesIO(provider.download(key))).namelist()
    assert sorted(names) == ["CLAUDE.md", "manifest.json", "settings.json"]
