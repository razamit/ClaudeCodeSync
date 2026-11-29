"""A file saved on this system can always be listed, diffed and restored here.

The verifier's scenario: on macOS or Linux, ``commands/note\\`` (a name that
ends in a backslash) was saved, and then every version holding it refused to
open with "not in normal form", because restore split names on ``\\`` and
save did not. A backslash separates folders only on Windows.
"""

import sys

import pytest
from typer.testing import CliRunner

from claude_cfg import core
from claude_cfg import snapshot as snap
from claude_cfg.cli import app, output
from claude_cfg.errors import UnsafeSnapshotEntryError
from claude_cfg.paths import claude_dir
from claude_cfg.restore_selection import RestoreSelection
from tests.memory_provider import MemoryProvider
from tests.sync_helpers import write_files

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="Windows cannot hold a backslash in a file name"
)

CFG = {"storage": "local", "tracked": ["settings.json", "commands/"]}
AWKWARD_NAMES = [
    "commands/note\\",
    "commands/a\\b.md",
    "commands/ leading space.md",
    "commands/trailing space.md ",
    "commands/..a",
    "commands/...b",
]


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 300)


def write_versions(text: str) -> None:
    write_files(claude_dir(), {"settings.json": '{"v": "%s"}' % text})
    write_files(claude_dir(), {name: text for name in AWKWARD_NAMES})


@pytest.fixture
def saved_with_awkward_names():
    write_versions("saved")
    provider = MemoryProvider()
    core.push("one", CFG, provider)
    write_versions("edited")
    return provider


@pytest.mark.parametrize("member_name", AWKWARD_NAMES)
def test_awkward_name_is_in_normal_form_here(member_name):
    snap.check_member_name(member_name, windows=False)


@pytest.mark.parametrize("member_name", ["commands/note\\", "commands\\.\\x", "a\\..\\b"])
def test_backslash_still_separates_on_windows(member_name):
    with pytest.raises(UnsafeSnapshotEntryError):
        snap.check_member_name(member_name, windows=True)


def test_diff_and_dry_run_list_every_awkward_name(saved_with_awkward_names):
    prepared = core.prepare_pull(1, CFG, saved_with_awkward_names)
    assert sorted(prepared.plan.to_overwrite) == sorted(AWKWARD_NAMES + ["settings.json"])


def test_partial_restore_opens_a_version_with_awkward_names(saved_with_awkward_names):
    selection = RestoreSelection.from_values(["settings.json"], False)
    prepared = core.prepare_pull(1, CFG, saved_with_awkward_names, selection=selection)
    assert prepared.plan.to_overwrite == ["settings.json"]


def test_restore_puts_every_awkward_name_back(saved_with_awkward_names):
    core.pull(1, CFG, saved_with_awkward_names)
    for name in AWKWARD_NAMES:
        assert (claude_dir() / name).read_text() == "saved", name


def test_cli_lists_diffs_and_restores_a_version_with_a_trailing_backslash(isolated_home):
    from claude_cfg import config as cfg_mod

    cfg_mod.save({**CFG, "local": {"path": str(isolated_home / "store")}})
    write_versions("saved")
    runner = CliRunner()
    assert runner.invoke(app, ["save", "one"]).exit_code == 0
    write_versions("edited")
    for args in (["list"], ["diff", "--point", "1"], ["restore", "--dry-run", "--point", "1"],
                 ["restore", "--dry-run", "--point", "1", "--only", "settings.json"],
                 ["restore", "--point", "1"]):
        result = runner.invoke(app, args)
        assert result.exit_code == 0, (args, result.output)
        assert "normal form" not in result.output
    assert (claude_dir() / "commands/note\\").read_text() == "saved"
