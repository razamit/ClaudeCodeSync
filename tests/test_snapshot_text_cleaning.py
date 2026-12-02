"""File names and MCP server names from a snapshot are printed on one line,
without control or format characters, so they cannot add lines of their own
to the output Claude reads back."""

import sys

import pytest
from typer.testing import CliRunner

from claude_cfg import config as cfg_mod
from claude_cfg import snapshot_names, tracked_files
from claude_cfg.cli import app, output
from claude_cfg.cli.file_list_output import print_file_group
from claude_cfg.cli.mcp_output import print_mcp_failures, print_mcp_plan, print_mcp_undo_result
from claude_cfg.cli.restore_output import print_left_untouched
from claude_cfg.errors import RestoreConflictError
from claude_cfg.mcp_server_plan import McpServerPlan
from claude_cfg.mcp_server_sync import McpApplyResult
from claude_cfg.paths import claude_dir
from claude_cfg.providers import get_provider
from claude_cfg.restore_plan import RestorePlan
from claude_cfg.restore_selection import no_match_message
from claude_cfg.restore_writer import RestoreWriter
from claude_cfg.snapshot_index import SnapshotEntry
from claude_cfg.snapshot_selection import describe_duplicates
from tests.sync_helpers import build_v3_zip, store_raw_zip, write_files

BIDI = chr(0x202E)
LINE_SEPARATOR = chr(0x2028)
ONE_CHARACTER_ESCAPE = chr(0x9B)
HOSTILE_NAME = f"skills/evil\n  + FAKE LINE injected by member name\x1b[31m{BIDI}.md"
# The same attack with characters Windows can hold in a name (it refuses
# codes 0 to 31): U+2028 breaks the line, U+009B is the one character
# form of ESC [.
WINDOWS_HOLDABLE_HOSTILE_NAME = (
    f"skills/evil{LINE_SEPARATOR}  + FAKE LINE injected by member name"
    f"{ONE_CHARACTER_ESCAPE}31m{BIDI}.md"
)
HOSTILE_SERVER = "srv\n  + FAKE SERVER\x1b[31m"
HIDDEN = ("\x1b", BIDI, "\r", LINE_SEPARATOR, ONE_CHARACTER_ESCAPE)


def assert_clean(text: str) -> None:
    assert all(c not in text for c in HIDDEN), repr(text)
    assert not any(line.lstrip().startswith("+ FAKE") for line in text.splitlines()), text


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 300)


def store_version_holding(isolated_home, member_name: str) -> None:
    write_files(claude_dir(), {"CLAUDE.md": "# mine"})
    cfg = {"storage": "local", "tracked": ["CLAUDE.md", "skills/"],
           "local": {"path": str(isolated_home / "store")}}
    cfg_mod.save(cfg)
    store_raw_zip(get_provider(cfg), build_v3_zip({"CLAUDE.md": "# theirs", member_name: "x"}))


@pytest.fixture
def windows_name_rules(monkeypatch):
    """Judge member names the Windows way on any system."""
    monkeypatch.setattr(snapshot_names, "running_on_windows", lambda: True)
    monkeypatch.setattr(tracked_files, "running_on_windows", lambda: True)


@pytest.mark.parametrize("member_name", [
    pytest.param(HOSTILE_NAME, id="control-characters", marks=pytest.mark.skipif(
        sys.platform == "win32",
        reason="Windows refuses a version holding a control character in a member name;"
               " test_windows_refusal_of_a_hostile_member_name_is_one_clean_line covers it")),
    pytest.param(WINDOWS_HOLDABLE_HOSTILE_NAME, id="characters-windows-can-hold"),
])
def test_diff_and_dry_run_print_a_hostile_member_name_on_one_line(isolated_home, member_name):
    store_version_holding(isolated_home, member_name)
    cli = CliRunner()
    for command in (["diff"], ["pull", "--dry-run"]):
        result = cli.invoke(app, command)
        assert result.exit_code == 0, result.output
        assert_clean(result.output)
        assert "FAKE LINE injected" in result.output


@pytest.mark.usefixtures("windows_name_rules")
def test_windows_refusal_of_a_hostile_member_name_is_one_clean_line(isolated_home):
    """On Windows the version is refused when it is opened, and the refusal
    quotes the name, so the refusal has to be cleaned the same way."""
    store_version_holding(isolated_home, HOSTILE_NAME)
    cli = CliRunner()
    for command in (["diff"], ["pull", "--dry-run"]):
        result = cli.invoke(app, command)
        assert result.exit_code == 1, result.output
        assert_clean(result.output)
        assert len(result.output.strip().splitlines()) == 1, result.output
        assert "Refusing zip entry Windows cannot hold" in result.output
        assert "FAKE LINE injected" in result.output


def test_file_group_cleans_each_path():
    with output.console.capture() as captured:
        print_file_group("Create", [HOSTILE_NAME], show_all=True, style="green", marker="+")
    assert_clean(captured.get())


def test_left_untouched_cleans_path_and_reason():
    with output.console.capture() as captured:
        print_left_untouched({HOSTILE_NAME: f"left untouched, it is a symlink to {HOSTILE_NAME}"})
    assert_clean(captured.get())


def test_mcp_printers_clean_server_names():
    plan = McpServerPlan(exact=True, to_add=[HOSTILE_SERVER], to_replace=[HOSTILE_SERVER],
                         to_remove=[HOSTILE_SERVER], only_local=[HOSTILE_SERVER])
    with output.console.capture() as captured:
        print_mcp_plan(plan, show_all=True, list_only_local=True)
        print_mcp_failures({HOSTILE_SERVER: f"failed for {HOSTILE_SERVER}"}, "note")
        print_mcp_undo_result(McpApplyResult(applied=[HOSTILE_SERVER], skipped_reason=HOSTILE_SERVER))
    assert_clean(captured.get())


def test_no_match_message_cleans_near_matches():
    near_name = f"skills/ev\n\x1b[31m{BIDI}il.md"
    message = no_match_message("skills/evil.md", [near_name])
    assert "skills/ev[31mil.md" in message
    assert_clean(message)


def test_conflict_error_message_cleans_paths(tmp_path):
    conflict = f"{HOSTILE_NAME} is a folder here but a file in the snapshot"
    plan = RestorePlan(target_dir=tmp_path, tracked_roots=[], exact=False, conflicts=[conflict])
    with pytest.raises(RestoreConflictError) as raised:
        RestoreWriter.check_destinations(plan)
    assert_clean(str(raised.value))


def test_duplicate_snapshot_message_cleans_machine_and_timestamp():
    entries = [
        SnapshotEntry(1, f"2026\x1b[31m{BIDI}", "snapshots/001_a.zip", "m", HOSTILE_SERVER, False),
        SnapshotEntry(1, "2026-01-01T00:00:00Z", "snapshots/001_b.zip", "m", "box", False),
    ]
    message = describe_duplicates(1, entries)
    assert len(message.splitlines()) == 3
    assert_clean(message)


def test_restore_result_cleans_the_source_platform_from_the_manifest():
    result = {"id": 1, "timestamp": "2026-01-01T00:00:00Z", "source_platform": "[red]evil\n  + FAKE\x1b",
              "target_platform": "darwin", "from_other_machine": False}
    with output.console.capture() as captured:
        output.print_restore_result(result)
    assert "[red]evil" in captured.get()
    assert_clean(captured.get())


def test_print_error_keeps_line_breaks_but_drops_escapes():
    with output.console.capture() as captured:
        output.print_error(f"first line\nsecond\x1b[31m line{BIDI}")
    text = captured.get()
    assert text.splitlines() == ["first line", "second[31m line"]


def test_windows_can_open_a_version_holding_the_holdable_hostile_name():
    snapshot_names.check_member_name(WINDOWS_HOLDABLE_HOSTILE_NAME, windows=True)
