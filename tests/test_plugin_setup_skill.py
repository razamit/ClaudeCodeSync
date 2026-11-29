"""Checks for the setup skill's text and the docs that list the skills.

The skill guides choosing a history folder and restoring on a new computer
(decision rows 23 and 24). It runs only when typed, pre-approves only the
read-only ``folder show``, confirms in the conversation before anything
changes, and never takes a key. Reads files only, apart from building one
small history to read the JSON keys the skill relies on.
"""

import json
import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from claude_cfg.cli import app
from claude_cfg.history_scan import HistoryScanManager
from tests.folder_helpers import save_versions
from tests.test_plugin_manifest import EXPECTED_SKILLS, REPO_ROOT, SKILLS_DIR, parse_frontmatter, skill_body

SETUP_FILE = SKILLS_DIR / "setup" / "SKILL.md"
CANCEL_CHOICE = '"Cancel, change nothing"'
# The start of every question the skill asks, in the order they appear.
SETUP_QUESTIONS = [
    "Ask what they want to do",
    "Ask for the folder's full path",
    "ask for the path again, with",
    "ask whether to restore settings from one of them",
    "ask whether to save this computer's history in the folder instead",
    "ask for the full path of their copy of the key file",
    "ask which one they want",
    "ask whether to restore everything or only some of the files",
    'Ask: "Restore this version now?"',
    "ask whether this computer should start saving its own history",
    "Ask whether to encrypt the history",
    'Ask: "Set this up now?"',
    'Ask: "Go back to the default folder now?"',
    'Ask: "Go back without copying the versions?"',
]
# Each confirmation, and the command it must come before.
CONFIRMATIONS = [
    ('Ask: "Restore this version now?"', 'config-history restore --from "<history>" --point N`'),
    ('Ask: "Set this up now?"', 'config-history folder use "<path>"`'),
    ('Ask: "Go back to the default folder now?"', "config-history folder use-default`"),
    ('Ask: "Go back without copying the versions?"', "config-history folder use-default --no-copy`"),
]


def body() -> str:
    return skill_body("setup")


def test_setup_skill_frontmatter():
    fields = parse_frontmatter(SETUP_FILE)
    assert fields["name"] == "setup"
    assert fields["disable-model-invocation"] == "true"
    assert fields["argument-hint"].strip()
    assert "Google Drive" in fields["description"] and "new computer" in fields["description"]


def test_setup_skill_pre_approves_only_the_two_read_only_show_commands():
    tools = parse_frontmatter(SETUP_FILE)["allowed-tools"]
    assert tools == ["Bash(config-history folder show)", "Bash(config-history folder show --json)"]
    for tool in tools:
        for character in "*$`;&|\"":
            assert character not in tool, tool


def test_setup_skill_says_every_other_command_asks_for_permission():
    text = body()
    assert "Every other command makes Claude Code ask the user for permission first." in text
    assert "If the user declines a permission prompt, say that nothing was changed and stop." in text


def test_every_question_offers_the_cancel_choice():
    text = body()
    assert (
        'Every question you ask in these steps offers "Cancel, change nothing" as its last choice'
        in text
    )
    assert "If the user picks it, say that nothing was changed and stop." in text
    positions = [text.index(question) for question in SETUP_QUESTIONS]
    assert positions == sorted(positions), "the questions are listed in the order they appear"
    ends = positions[1:] + [len(text)]
    for question, start, end in zip(SETUP_QUESTIONS, positions, ends):
        assert CANCEL_CHOICE in text[start:end], question


@pytest.mark.parametrize("question, command", CONFIRMATIONS)
def test_each_confirmation_comes_before_the_command_that_changes_things(question, command):
    text = body()
    asked = text.index(question)
    assert asked < text.index(command)
    assert text.index(CANCEL_CHOICE, asked) < text.index(command)
    assert "Then stop and wait for the answer" in text[asked:asked + 120]


def test_confirmations_need_a_clear_yes_and_the_prompt_is_only_a_second_check():
    text = body()
    assert text.count("Go on only after a clear yes") >= 3
    assert text.count("never a replacement for this confirmation") >= 2
    assert "Only after a clear yes, run `config-history folder use-default --no-copy`" in text


def test_the_flow_runs_in_order():
    text = body()
    steps = [
        "config-history folder show --json`",
        'config-history folder scan "<path>" --json`',
        'config-history history --from "<history>"`',
        'config-history restore --dry-run --from "<history>" --point N`',
        'Ask: "Restore this version now?"',
        'config-history restore --from "<history>" --point N`',
        "restart Claude Code",
        "`/config-history:undo` reverts this restore",
        "Ask whether to encrypt",
        'Ask: "Set this up now?"',
        'config-history folder use "<path>"`',
        "config-history folder use-default`",
    ]
    positions = [text.index(step) for step in steps]
    assert positions == sorted(positions)


KEY_RULES = [
    "Never ask for, accept or repeat a passphrase or a key in the conversation.",
    "This skill only takes the path of a key file.",
    "tell them to treat it as exposed",
    "Never read, print or copy the contents of a key file: no `cat`, no Read tool",
    "Never ask for the key itself.",
]


@pytest.mark.parametrize("rule", KEY_RULES)
def test_hard_rules_about_keys_are_stated(rule):
    assert rule in body()


def test_paths_are_quoted_and_unsafe_ones_refused():
    text = body()
    assert "Put every path in a command in double quotes." in text
    assert "a double quote, a backtick, `$(`, any other `$`, or a line break, run nothing" in text
    assert "the history paths the scan prints" in text
    commands = re.findall(r"`(config-history [^`]+)`", text)
    for command in commands:
        for placeholder in re.findall(r"<[a-z ]+>", command):
            if placeholder != "<computer name>":
                assert f'"{placeholder}"' in command, command


def test_previews_put_dry_run_first_and_exact_is_never_used():
    text = body()
    previews = re.findall(r"config-history restore [^`]*--dry-run", text)
    assert previews and all(p.startswith("config-history restore --dry-run") for p in previews)
    assert "--exact`" not in text.replace("Never add `--exact` here.", "")


def test_the_user_is_never_told_to_type_a_shell_command():
    text = body()
    assert "The user types slash commands, never shell commands." in text
    assert "Never tell them to run `config-history` themselves" in text
    assert "`claude-cfg restore` in a terminal" in text


def test_the_skill_names_the_honest_limits_and_after_restore_steps():
    text = body()
    for phrase in ("stay readable in the folder, even when encrypted",
                   "let the sync app finish before shutting the computer down",
                   "Plugins listed in the restored settings may need installing again",
                   "sign in again, since credentials are never saved",
                   "including the sync provider and anyone who gets into the account",
                   "config-history never creates it"):
        assert phrase in text, phrase


def _source_text() -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in (REPO_ROOT / "claude_cfg").rglob("*.py"))


@pytest.mark.parametrize("message", [
    "History folder set", "Nothing was changed", "Wrong passphrase or corrupted snapshot",
    "are encrypted", "--no-copy",
])
def test_the_output_the_skill_waits_for_is_what_the_tool_prints(message):
    assert message in body()
    assert message in _source_text()


def test_the_json_keys_the_skill_reads_exist(tmp_path):
    shown = json.loads(CliRunner().invoke(app, ["folder", "show", "--json"]).output)
    folder = tmp_path / "Drive"
    save_versions(folder / "laptop-1a2b3c", tmp_path / "source", ["first"])
    scanned = HistoryScanManager(None).scan(folder).histories[0].to_dict()
    text = body()
    for key in ("setup", "history_folder", "versions", "available", "problem"):
        assert key in shown and f"`{key}`" in text, key
    for key in ("computer_name", "newest_timestamp", "this_computer", "empty_version_files", "path"):
        assert key in scanned and f"`{key}`" in text, key
    assert scanned["kind"] in ("computer", "root") and "`root`" in text


def test_readme_lists_every_skill_in_its_table():
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| `/config-history:([a-z]+)", readme, re.MULTILINE)
    assert set(rows) == EXPECTED_SKILLS and len(rows) == len(EXPECTED_SKILLS)
    assert "The plugin has four skills" in readme


def test_security_counts_four_skills_and_names_setup():
    security = (REPO_ROOT / "SECURITY.md").read_text(encoding="utf-8")
    assert "There are four." in security and "/config-history:setup" in security
    assert "There are three." not in security


def test_setup_skill_file_exists_where_the_plugin_looks():
    assert Path(SETUP_FILE).is_file()
