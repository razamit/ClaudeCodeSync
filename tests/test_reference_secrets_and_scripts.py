"""Secrets and command output never travel by reference, and a script is
known by its name or its ``#!`` line, never by its execute bit alone.

The reviewer's scenarios: a hook command ``. ~/.claude/hooks/.env; jq ...
>> ~/.claude/hooks/bash-command-log.txt`` put the secrets file and the
command log into every version, since any file under ``hooks/`` passed. On
a mount where every file is executable, the execute bit let any referenced
file through. And versions saved by the released 0.2.0 and by later
development builds store no execute bit, so an extensionless status line
script was held back on restore.
"""

import json
import os
import sys

import pytest

from claude_cfg import core
from claude_cfg.file_references import is_script, may_add_by_reference
from claude_cfg.paths import claude_dir
from claude_cfg.tracked_files import expand_referenced_files
from tests.memory_provider import MemoryProvider
from tests.sync_helpers import store_raw_zip, write_files, zip_from_an_earlier_build

needs_modes = pytest.mark.skipif(sys.platform == "win32", reason="no execute bit here")
CFG = {"storage": "local", "tracked": ["settings.json"]}


def settings_with_hook(command: str) -> str:
    return json.dumps({"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": command}]}]}})


def test_env_file_and_command_log_in_hooks_are_not_added_but_the_script_is(tmp_path):
    command = ("set -a; . ~/.claude/hooks/.env; ~/.claude/hooks/run.sh; "
               "jq -r .tool_input.command >> ~/.claude/hooks/bash-command-log.txt")
    write_files(tmp_path, {
        "settings.json": settings_with_hook(command), "hooks/.env": "SLACK_TOKEN=x",
        "hooks/bash-command-log.txt": "ls\n", "hooks/run.sh": "#!/bin/sh",
    })
    assert expand_referenced_files(["settings.json"], tmp_path) == ["settings.json", "hooks/run.sh"]


@pytest.mark.parametrize("secret", [
    "hooks/.env", "hooks/.ENV", "hooks/.env.local", "scripts/.env.production", "bin/server.pem",
    "hooks/id_ed25519.key", "notes/deploy.KEY", ".env", "scripts/run.sh.pem",
])
def test_secrets_are_never_added_in_any_folder(tmp_path, secret):
    write_files(tmp_path, {"CLAUDE.md": f"Load ~/.claude/{secret} first.", secret: "x"})
    assert expand_referenced_files(["CLAUDE.md"], tmp_path) == ["CLAUDE.md"]
    assert not may_add_by_reference(secret, b"#!")


@pytest.mark.parametrize("redirect", [
    ">", ">>", "> ", ">>  ", "2>", "&>", "| tee ", "| tee -a ", "|tee  -a  ", '>> "', "> '",
])
def test_an_output_target_is_not_a_reference(tmp_path, redirect):
    command = f"~/.claude/hooks/run.sh {redirect}~/.claude/hooks/out.sh"
    write_files(tmp_path, {
        "settings.json": settings_with_hook(command), "hooks/run.sh": "#!/bin/sh",
        "hooks/out.sh": "#!/bin/sh",
    })
    assert expand_referenced_files(["settings.json"], tmp_path) == ["settings.json", "hooks/run.sh"]


def test_an_output_target_named_elsewhere_as_input_is_still_added(tmp_path):
    write_files(tmp_path, {
        "settings.json": settings_with_hook("~/.claude/hooks/gen.sh > ~/.claude/hooks/notes.md"),
        "CLAUDE.md": "Read ~/.claude/hooks/notes.md for the summary.",
        "hooks/gen.sh": "#!/bin/sh", "hooks/notes.md": "# notes",
    })
    assert expand_referenced_files(["settings.json", "CLAUDE.md"], tmp_path) == [
        "settings.json", "CLAUDE.md", "hooks/gen.sh", "hooks/notes.md",
    ]


@pytest.mark.parametrize("denied_folder", ["sessions", "paste-cache", "telemetry", "usage-data"])
@pytest.mark.parametrize("allowed_name", ["notes.md", "run.sh"])
def test_denied_folders_win_over_markdown_and_scripts(tmp_path, denied_folder, allowed_name):
    state_file = f"{denied_folder}/{allowed_name}"
    write_files(tmp_path, {"CLAUDE.md": f"See ~/.claude/{state_file} for details.", state_file: "x"})
    assert expand_referenced_files(["CLAUDE.md"], tmp_path) == ["CLAUDE.md"]


@pytest.mark.parametrize("denied_name", [
    "mcp-needs-auth-cache.json", "stats-cache.json", "settings.local.json", ".claude.json",
    ".claude.json.backup.1700000000",
])
def test_denied_names_win_inside_a_tooling_folder(tmp_path, denied_name):
    state_file = f"hooks/{denied_name}"
    write_files(tmp_path, {"CLAUDE.md": f"See ~/.claude/{state_file} for details.", state_file: "{}"})
    assert expand_referenced_files(["CLAUDE.md"], tmp_path) == ["CLAUDE.md"]
    assert not may_add_by_reference(state_file, b"#!")


@needs_modes
def test_the_execute_bit_alone_adds_nothing(tmp_path):
    """A mount that marks every file executable (WSL's /mnt/c, some SMB shares)."""
    write_files(tmp_path, {
        "settings.json": settings_with_hook("jq -r .tool_input.command ; cat ~/.claude/command-log.txt"),
        "command-log.txt": "ls\n",
    })
    os.chmod(tmp_path / "command-log.txt", 0o755)
    assert expand_referenced_files(["settings.json"], tmp_path) == ["settings.json"]


def test_a_shebang_line_makes_an_extensionless_file_a_script(tmp_path):
    write_files(tmp_path, {
        "settings.json": json.dumps({"statusLine": {"command": "~/.claude/statusline"}}),
        "statusline": "#!/bin/sh\necho hi",
    })
    assert expand_referenced_files(["settings.json"], tmp_path) == ["settings.json", "statusline"]


@pytest.mark.parametrize("name, first_bytes, expected", [
    ("statusline", b"#!", True), ("tool.PY", b"", True), ("notes.txt", b"", False),
    ("notes.txt", b"# ", False), ("README.md", b"", False),
])
def test_one_definition_of_a_script(name, first_bytes, expected):
    assert is_script(name, first_bytes) is expected


def test_an_extensionless_script_from_a_development_build_is_restored():
    provider = MemoryProvider()
    files = {"settings.json": '{"statusLine": {"command": "~/.claude/statusline"}}',
             "statusline": "#!/bin/sh\necho hi", "statusline-notes": "plain text"}
    store_raw_zip(provider, zip_from_an_earlier_build(files, list(files)))
    plan = core.prepare_pull(1, CFG, provider).plan
    assert "statusline" in plan.to_create
    assert list(plan.left_untouched) == ["statusline-notes"]
