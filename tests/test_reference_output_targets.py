"""Output targets are skipped only in settings files, where the text is
commands; prose that names a file after a ``>`` still carries it.

The checker's scenarios: the first round skipped any reference right after
``>``, ``>>`` or ``tee`` in every scanned file, so ``CLAUDE.md`` lost the
handoff template it names in an XML tag, a blockquote, after an arrow or a
``<br>``. Inside settings files it missed ``>|``, ``>&``, ``&>``, ``tee``
with options other than ``-a`` and ``tee`` with two files.
"""

import json

import pytest

from claude_cfg.file_references import is_script
from claude_cfg.tracked_files import expand_referenced_files
from tests.sync_helpers import write_files

FILES = {
    "handoffs/TEMPLATE.md": "# template", "tool.py": "print()", "hooks/a.sh": "#!/bin/sh",
    "hooks/log.txt": "log", "hooks/run.sh": "#!/bin/sh", "notes.md": "notes",
}

MARKDOWN_FORMS = {
    "xml tag": ("<template>~/.claude/handoffs/TEMPLATE.md</template>", "handoffs/TEMPLATE.md"),
    "tag on the line before": (
        "<important>\n~/.claude/handoffs/TEMPLATE.md is the template\n</important>",
        "handoffs/TEMPLATE.md",
    ),
    "blockquote": ("> ~/.claude/handoffs/TEMPLATE.md is the template", "handoffs/TEMPLATE.md"),
    "arrow": ("handoff template -> ~/.claude/handoffs/TEMPLATE.md", "handoffs/TEMPLATE.md"),
    "fat arrow": ("statusline => ~/.claude/tool.py", "tool.py"),
    "html break": ("see<br>~/.claude/handoffs/TEMPLATE.md", "handoffs/TEMPLATE.md"),
    "the word tee": ("pipe it through tee ~/.claude/hooks/a.sh", "hooks/a.sh"),
}


@pytest.mark.parametrize("label", list(MARKDOWN_FORMS))
def test_markdown_that_names_a_file_after_a_greater_than_sign_adds_it(tmp_path, label):
    text, expected = MARKDOWN_FORMS[label]
    write_files(tmp_path, {**FILES, "CLAUDE.md": text})
    assert expand_referenced_files(["CLAUDE.md"], tmp_path) == ["CLAUDE.md", expected]


def settings_with_hook(command: str) -> str:
    return json.dumps({"hooks": {"PostToolUse": [{"hooks": [{"type": "command", "command": command}]}]}})


def referenced_by_command(folder, command: str) -> list[str]:
    write_files(folder, {**FILES, "settings.json": settings_with_hook(command)})
    return expand_referenced_files(["settings.json"], folder)[1:]


@pytest.mark.parametrize("command", [
    "jq . >> ~/.claude/hooks/log.txt", "jq . >>~/.claude/hooks/log.txt",
    "jq . 2> ~/.claude/hooks/log.txt", "jq . > ~/.claude/hooks/run.sh",
    'jq . >> "~/.claude/hooks/log.txt"', "jq . >> '~/.claude/hooks/log.txt'",
    "jq . | tee ~/.claude/hooks/log.txt", "jq . | tee -a ~/.claude/hooks/log.txt",
    "date >> ~/.claude/notes.md",
])
def test_settings_output_targets_from_the_first_round_are_still_skipped(tmp_path, command):
    assert referenced_by_command(tmp_path, command) == []


@pytest.mark.parametrize("command", [
    "jq . >| ~/.claude/hooks/run.sh", "jq . >& ~/.claude/hooks/run.sh",
    "jq . &> ~/.claude/hooks/run.sh", "jq . &>> ~/.claude/hooks/run.sh",
    "jq . | tee -i ~/.claude/hooks/run.sh", "jq . | tee -ai ~/.claude/hooks/run.sh",
    "jq . | tee --append ~/.claude/hooks/run.sh", "jq . | tee -a -- ~/.claude/hooks/run.sh",
    "jq . | tee /tmp/copy ~/.claude/hooks/run.sh", 'jq . | tee "/tmp/a b" ~/.claude/hooks/run.sh',
    "jq . | tee ~/.claude/hooks/log.txt ~/.claude/hooks/run.sh",
])
def test_wider_settings_output_targets_are_skipped(tmp_path, command):
    assert referenced_by_command(tmp_path, command) == []


def test_a_tee_with_long_earlier_arguments_still_skips_its_output_target(tmp_path):
    """The redirection is looked for up to 256 characters back; here ``tee``
    sits about 150 characters before the reference, beyond a 64 look-back."""
    earlier_files = " ".join(f"/var/tmp/hook-copy-{index:02d}.log" for index in range(5))
    command = f"jq . | tee -a {earlier_files} ~/.claude/hooks/run.sh"
    assert 64 < command.index("~/.claude") - command.index("tee") < 256
    assert referenced_by_command(tmp_path, command) == []


@pytest.mark.parametrize("command", [
    "true > /dev/null; ~/.claude/hooks/a.sh", "~/.claude/hooks/a.sh > /dev/null 2>&1",
    "foo 2>&1 | ~/.claude/hooks/a.sh", "foo > >(~/.claude/hooks/a.sh)",
    'sh "~/.claude/hooks/a.sh"', "~/.claude/hooks/a.sh <<< x", "committee ~/.claude/hooks/a.sh",
])
def test_a_script_a_settings_command_runs_is_still_added(tmp_path, command):
    assert referenced_by_command(tmp_path, command) == ["hooks/a.sh"]


@pytest.mark.parametrize("command", [
    "gen | tee ~/.claude/hooks/run.sh; ~/.claude/hooks/run.sh",
    "gen > ~/.claude/hooks/run.sh && sh ~/.claude/hooks/run.sh",
])
def test_a_script_written_and_then_run_on_one_line_is_added(tmp_path, command):
    assert referenced_by_command(tmp_path, command) == ["hooks/run.sh"]


def test_a_settings_file_that_is_not_valid_json_still_skips_output_targets(tmp_path):
    write_files(tmp_path, {**FILES, "settings.json": '{"command": "jq . &> ~/.claude/hooks/run.sh",'})
    assert expand_referenced_files(["settings.json"], tmp_path) == ["settings.json"]


@pytest.mark.parametrize("name", [
    "tool.lua", "tool.awk", "tool.ksh", "tool.csh", "tool.nu", "View.tsx", "View.jsx",
    "Module.psm1", "notify.applescript", "TOOL.LUA",
])
def test_more_script_extensions_count_as_scripts(tmp_path, name):
    assert is_script(name, b"")
    write_files(tmp_path, {"settings.json": json.dumps({"statusLine": {"command": f"~/.claude/{name}"}}),
                           name: "x"})
    assert expand_referenced_files(["settings.json"], tmp_path) == ["settings.json", name]


@pytest.mark.parametrize("first_bytes, expected", [
    (b"\xef\xbb\xbf#!/bin/sh", True), (b"\xef\xbb\xbf# not", False), (b"\n#!/bin/sh", False),
    (b" #!/bin/sh", False), (b"", False),
])
def test_a_shebang_after_a_byte_order_mark_counts(first_bytes, expected):
    assert is_script("statusline", first_bytes) is expected


def test_a_referenced_file_with_a_byte_order_mark_before_its_shebang_travels(tmp_path):
    (tmp_path / "statusline").write_bytes(b"\xef\xbb\xbf#!/bin/sh\necho hi\n")
    (tmp_path / "plain").write_bytes(b"echo hi\n")
    command = "~/.claude/statusline; ~/.claude/plain"
    write_files(tmp_path, {"settings.json": json.dumps({"statusLine": {"command": command}})})
    assert expand_referenced_files(["settings.json"], tmp_path) == ["settings.json", "statusline"]
