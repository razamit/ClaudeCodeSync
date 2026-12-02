"""Checks for the setup skill's text and the docs that list the skills.

The skill guides choosing a history folder and restoring on a new computer
(decision rows 23 and 24). It runs only when typed, pre-approves only the
read-only ``folder show``, confirms in the conversation before anything
changes, and never takes a key. Reads files only. Whether the commands,
options, JSON keys and messages the skill names are the tool's own is
checked against real runs in ``test_setup_skill_commands.py`` and
``test_setup_skill_messages.py``.
"""

import re
from pathlib import Path

import pytest

from tests.test_plugin_manifest import EXPECTED_SKILLS, REPO_ROOT, SKILLS_DIR, parse_frontmatter, skill_body

SETUP_FILE = SKILLS_DIR / "setup" / "SKILL.md"
CANCEL_CHOICE = '"Cancel, change nothing"'
# The start of every question the skill asks, in the order they appear.
SETUP_QUESTIONS = [
    "Ask whether to give it one in the same folder",
    "Ask for the full path of their copy of the key file, with",
    "Ask what they want to do",
    "Ask for the folder's full path",
    "ask for the path again, with",
    "Ask whether they meant its parent folder",
    "ask whether to restore settings from one of them",
    "ask whether to save this computer's history in the folder instead",
    "ask for the full path of their copy of the key file",
    "ask which one they want",
    "Ask whether to go on",
    "ask whether to restore everything or only some of the files",
    'Ask: "Restore this version now?"',
    "ask whether this computer should start saving its own history",
    "Ask whether to encrypt the history",
    'Ask: "Set this up now?"',
    'Ask: "Go back to the default folder now?"',
    'Ask: "Go back without copying the versions?"',
    "Ask whether to use the parent folder",
    'Offer "Encrypt with this computer\'s key"',
    "Ask for the full path of their copy of that key file",
    "Ask which of the two they want",
    "ask for the full path of their copy of it",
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


def test_no_instruction_opens_a_key_file():
    """The one mention of `cat` and of a key file's contents is the rule
    against them, and the only commands named are the tool's own."""
    text = body()
    assert text.count("`cat`") == 1 and text.count("contents") == 1
    commands = set(re.findall(r"`([a-z][a-z-]*) [^`]*`", text))
    assert commands == {"config-history", "claude-cfg"}, commands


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


def test_only_the_already_saving_line_counts_as_already_set_up():
    """Failures also say "Nothing was changed", so the skill must not key on it."""
    text = body()
    assert 'If the output starts with "Already saving to", tell the user it was already set up' in text
    assert '"Nothing was changed"' not in text
    assert "Any other output that is not a success is a failure" in text


def test_each_confirmation_is_asked_even_when_the_prompt_is_off():
    text = body()
    assert "asked in the conversation even when Claude Code's permission prompt is turned off" in text
    assert "say instead that nothing more was changed" in text


def test_going_back_without_copying_is_only_for_a_folder_gone_for_good():
    text = body()
    assert "Going back without copying them is only for a folder that is gone for good." in text
    assert "it can never save to that same folder again" in text
    assert 'recommend "Cancel, change nothing" and fixing that first' in text


def test_the_restore_hint_in_the_kept_line_is_not_passed_on():
    assert "Do not pass on the rest of that line." in body()


def test_a_missing_key_file_never_gets_a_new_key():
    text = body()
    assert "`key_file_present` is false" in text
    assert "do not offer a new key" in text


def _anchors(markdown: str) -> set:
    """GitHub's anchors for the headings of a Markdown file."""
    headings = re.findall(r"^#+ (.+)$", markdown, re.MULTILINE)
    return {re.sub(r"[^a-z0-9 -]", "", heading.lower()).replace(" ", "-") for heading in headings}


@pytest.mark.parametrize("source", ["README.md", "HISTORY-FOLDER.md", "SECURITY.md", "PORTABILITY.md"])
def test_links_between_the_docs_reach_a_heading(source):
    """The history folder detail moved out of the README; its links must still land."""
    text = (REPO_ROOT / source).read_text(encoding="utf-8")
    for target, anchor in re.findall(r"\]\(([A-Z-]+\.md)?#([a-z0-9-]+)\)", text):
        linked = (REPO_ROOT / target).read_text(encoding="utf-8") if target else text
        assert anchor in _anchors(linked), (source, target, anchor)


def test_readme_lists_every_skill_in_its_table():
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| `/config-history:([a-z]+)", readme, re.MULTILINE)
    assert set(rows) == EXPECTED_SKILLS and len(rows) == len(EXPECTED_SKILLS)
    assert "The plugin has four skills" in readme


def test_security_counts_four_skills_and_names_setup():
    security = (REPO_ROOT / "SECURITY.md").read_text(encoding="utf-8")
    assert "There are four." in security and "/config-history:setup" in security
    assert "There are three." not in security


def _step(text: str, number: int) -> str:
    start = text.index(f"\n{number}. ")
    following = re.search(r"\n(\d+\. |When a command fails)", text[start + 1:])
    return text[start:start + 1 + following.start()] if following else text[start:]


def test_a_computer_not_set_up_is_told_so_and_offered_the_plugins_own_folder_first():
    """Decision row 34: nothing is saved until setup, which offers the
    plugin's own folder, a chosen folder, a restore, then cancel."""
    text = body()
    assert 'If `setup` is "none", config-history is not set up yet' in _step(text, 1)
    assert "nothing is being saved yet" in _step(text, 1)
    choices = [
        "Save the history in the plugin's own folder on this computer.",
        "Save the history to a folder they choose",
        "Restore settings from a history in a folder, for a new computer.",
        CANCEL_CHOICE,
    ]
    step_2 = _step(text, 2)
    positions = [step_2.index(choice) for choice in choices]
    assert positions == sorted(positions)
    assert 'Offer this only when `setup` is "none".' in step_2
    assert "For the plugin's own folder, go to step 10." in step_2


def test_the_plugins_own_folder_is_confirmed_before_it_is_set_up():
    step_10 = _step(body(), 10)
    for fact in ("this computer only", "not encrypted", "only their user account can read it",
                 "automatic saving is on"):
        assert fact in step_10, fact
    asked = step_10.index('Ask: "Set this up now?"')
    command = step_10.index("Then run `config-history folder use-default`")
    assert asked < step_10.index(CANCEL_CHOICE, asked) < command
    assert "Go on only after a clear yes." in step_10[asked:command]
    assert "never a replacement for this confirmation" in step_10[asked:command]
    assert 'If the output starts with "Already saving to"' in step_10[command:]


def test_the_steps_read_right_for_a_computer_not_set_up():
    text = body()
    assert 'When `setup` was "none", say first that nothing is saved on this computer' in _step(text, 5)
    assert "for that choice, go to step 10" in _step(text, 5)
    step_7 = _step(text, 7)
    assert (
        'when `setup` was "none" and the scan showed no history of this computer (`this_computer`) in '
        "the folder: that a new history starts there, that the first version of their settings is saved "
        "right away"
    ) in step_7
    assert (
        'when `setup` was "none" and the scan showed a history of this computer in the folder: that '
        "the versions this computer saved there before are kept as they are, that a full copy"
    ) in step_7
    assert (
        'when `setup` was "none" and `history_path` was not null: that the versions an earlier setup left '
        "on this computer are not copied: they are moved, whole, from `history_path` to a folder beside it"
    ) in step_7
    assert "a new history starts there, and the first version of their settings is saved right away" in _step(text, 10)
    assert "`versions` in step 1 was 0" in _step(text, 4)


def test_setup_skill_file_exists_where_the_plugin_looks():
    assert Path(SETUP_FILE).is_file()


def test_a_setup_from_nothing_asks_for_no_key_file_because_of_earlier_versions():
    """Decision row 37: earlier versions never block setup, so step 1 only
    says how many there are, and step 6 is the usual encryption question."""
    text = body()
    step_1 = _step(text, 1)
    none_part = step_1[:step_1.index("Otherwise tell the user")]
    assert "that setting it up starts a new history and keeps them" in none_part
    assert "key file" not in none_part and "encrypted" not in none_part
    assert _step(text, 6).lstrip().startswith("6. Ask whether to encrypt the history in the folder")


def test_the_plugins_own_folder_is_never_encrypted_and_names_where_earlier_versions_went():
    """Row 34 point 4, as row 37 restores it: no encryption option in step 10."""
    step_10 = _step(body(), 10)
    assert "Then run `config-history folder use-default`, never with an encryption option." in step_10
    assert "--encrypt" not in step_10 and "--key-file" not in step_10
    assert "the versions an earlier setup left there are moved, whole, to a folder beside it" in step_10
    moved = step_10.index('When a line starts with "Moved the"')
    assert "they type `/config-history:setup`, choose to restore settings from a history in a folder" in step_10[moved:]


def test_the_kept_rule_of_the_restore_preview_cannot_swallow_the_kept_versions_line():
    text = body()
    assert 'If a line of the restore preview starts with "Kept"' in _step(text, 5)
    assert "This is about the restore preview only" in _step(text, 5)
    assert (
        'that the versions already saved in that folder were kept, and how many, when a line starts with "Kept the"'
    ) in _step(text, 8)
