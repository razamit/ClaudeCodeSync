"""A reference adds only scripts and Markdown files, and never what the deny list names.

The verifier's scenario: a PreToolUse hook in settings.json appends every
shell command to ``~/.claude/bash-command-log.txt`` (the example in Claude
Code's hooks documentation). Under the old deny list that log was captured
in every version and rewound by a restore. ``debug/latest``,
``sessions/123.json``, ``paste-cache/p1.txt`` and
``mcp-needs-auth-cache.json`` were captured when CLAUDE.md named them.
"""

import codecs
import json
import os
import sys

import pytest

from claude_cfg.file_references import REFERENCE_RULES, may_add_by_reference
from claude_cfg.tracked_files import expand_referenced_files
from tests.sync_helpers import write_files

needs_modes = pytest.mark.skipif(sys.platform == "win32", reason="no execute bit or symlinks here")


def test_hook_output_file_named_in_a_hook_command_is_not_added(tmp_path):
    command = (
        "jq -r '.tool_input.command' >> ~/.claude/bash-command-log.txt"
    )
    write_files(tmp_path, {
        "settings.json": json.dumps({"hooks": {"PreToolUse": [
            {"matcher": "Bash", "hooks": [{"type": "command", "command": command}]},
        ]}}),
        "bash-command-log.txt": "ls\n",
    })
    assert expand_referenced_files(["settings.json"], tmp_path) == ["settings.json"]


@pytest.mark.parametrize("state_file", [
    "sessions/123.json", "paste-cache/p1.txt", "mcp-needs-auth-cache.json",
    "debug/abc.txt", "file-history/x/1.md", "telemetry/t.json", "usage-data/u.json",
    "cache/c.md", "debug/run.sh",
])
def test_state_files_named_in_claude_md_are_not_added(tmp_path, state_file):
    write_files(tmp_path, {"CLAUDE.md": f"See ~/.claude/{state_file} for details.", state_file: "x"})
    assert expand_referenced_files(["CLAUDE.md"], tmp_path) == ["CLAUDE.md"]


@needs_modes
def test_symlink_is_judged_by_its_own_name_and_by_its_target(tmp_path):
    write_files(tmp_path, {"debug/abc.txt": "debug text", "notes/real.md": "# real"})
    os.symlink(tmp_path / "debug" / "abc.txt", tmp_path / "latest.md")
    os.symlink(tmp_path / "notes" / "real.md", tmp_path / "notes" / "latest")
    write_files(tmp_path, {"CLAUDE.md": "See ~/.claude/latest.md and ~/.claude/notes/latest for details."})
    assert expand_referenced_files(["CLAUDE.md"], tmp_path) == ["CLAUDE.md"]


@needs_modes
def test_debug_latest_symlink_is_not_added(tmp_path):
    write_files(tmp_path, {"debug/abc.txt": "debug text"})
    os.symlink(tmp_path / "debug" / "abc.txt", tmp_path / "debug" / "latest")
    write_files(tmp_path, {"CLAUDE.md": "Read ~/.claude/debug/latest when it breaks."})
    assert expand_referenced_files(["CLAUDE.md"], tmp_path) == ["CLAUDE.md"]


@needs_modes
def test_executable_file_without_a_script_extension_is_added(tmp_path):
    write_files(tmp_path, {"CLAUDE.md": "Run ~/.claude/tools/check first.", "tools/check": "#!/bin/sh"})
    os.chmod(tmp_path / "tools" / "check", 0o755)
    assert expand_referenced_files(["CLAUDE.md"], tmp_path) == ["CLAUDE.md", "tools/check"]


def test_file_in_a_script_folder_is_added(tmp_path):
    write_files(tmp_path, {"CLAUDE.md": "Uses ~/.claude/bin/tool.conf for setup.", "bin/tool.conf": "x"})
    assert expand_referenced_files(["CLAUDE.md"], tmp_path) == ["CLAUDE.md", "bin/tool.conf"]


def test_plain_text_and_json_outside_script_folders_are_not_added(tmp_path):
    write_files(tmp_path, {
        "CLAUDE.md": "See ~/.claude/notes.txt and ~/.claude/state/flags.json for details.",
        "notes.txt": "x", "state/flags.json": "{}",
    })
    assert expand_referenced_files(["CLAUDE.md"], tmp_path) == ["CLAUDE.md"]


def test_deny_list_wins_inside_a_script_folder(tmp_path):
    write_files(tmp_path, {
        "CLAUDE.md": "See ~/.claude/hooks/run.log and ~/.claude/hooks/events.jsonl for details.",
        "hooks/run.log": "x", "hooks/events.jsonl": "{}",
    })
    assert expand_referenced_files(["CLAUDE.md"], tmp_path) == ["CLAUDE.md"]


def test_owner_history_shape_keeps_its_scripts_and_template(tmp_path):
    """Hook scripts in hook commands, the status line and a template in CLAUDE.md."""
    write_files(tmp_path, {
        "settings.json": json.dumps({
            "permissions": {"deny": ["Read(~/.claude/history.jsonl)"]},
            "hooks": {
                "PreToolUse": [{"hooks": [
                    {"command": "python3 ~/.claude/hooks/agent-browser-session-guard.py"},
                ]}],
                "Stop": [{"hooks": [{"command": "~/.claude/hooks/notify.sh"}]}],
            },
            "statusLine": {"command": "python3 ~/.claude/statusline-command.py"},
        }),
        "CLAUDE.md": "Write a handoff from `~/.claude/handoffs/TEMPLATE.md`.",
        "hooks/agent-browser-session-guard.py": "# guard",
        "hooks/notify.sh": "#!/bin/sh",
        "statusline-command.py": "# status",
        "handoffs/TEMPLATE.md": "# template",
        "history.jsonl": "{}",
    })
    assert expand_referenced_files(["settings.json", "CLAUDE.md"], tmp_path) == [
        "settings.json", "CLAUDE.md",
        "handoffs/TEMPLATE.md", "hooks/agent-browser-session-guard.py", "hooks/notify.sh",
        "statusline-command.py",
    ]


def test_settings_with_a_byte_order_mark_still_skips_permissions(tmp_path):
    settings = json.dumps({
        "permissions": {"deny": ["Read(~/.claude/private-tool.sh)"]},
        "statusLine": {"command": "~/.claude/statusline.sh"},
    })
    (tmp_path / "settings.json").write_bytes(codecs.BOM_UTF8 + settings.encode("utf-8"))
    write_files(tmp_path, {"private-tool.sh": "#!/bin/sh", "statusline.sh": "#!/bin/sh"})
    assert expand_referenced_files(["settings.json"], tmp_path) == ["settings.json", "statusline.sh"]


def test_rules_live_in_one_named_place():
    assert ".md" in REFERENCE_RULES.allowed_extensions
    assert {"hooks", "scripts", "bin"} == set(REFERENCE_RULES.allowed_top_folders)
    assert "mcp-needs-auth-cache.json" in REFERENCE_RULES.denied_names
    assert not may_add_by_reference("bash-command-log.txt")
    # A file that starts with "#!" is a script, whatever its name.
    assert may_add_by_reference("bash-command-log.txt", b"#!")
