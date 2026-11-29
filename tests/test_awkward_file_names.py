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


@pytest.fixture
def awkward_names_restored_by_creating_them():
    """Version 1 holds every awkward name, version 2 none, and restoring
    version 1 creates them all."""
    write_versions("saved")
    provider = MemoryProvider()
    core.push("one", CFG, provider)
    for name in AWKWARD_NAMES:
        (claude_dir() / name).unlink()
    write_files(claude_dir(), {"settings.json": '{"v": "two"}'})
    core.push("two", CFG, provider)
    core.pull(1, CFG, provider)
    return provider


def test_undo_removes_every_awkward_name_a_restore_created(awkward_names_restored_by_creating_them):
    undone = core.undo()
    assert sorted(undone.removed) == sorted(AWKWARD_NAMES)
    assert undone.not_removed == []
    assert not any((claude_dir() / name).exists() for name in AWKWARD_NAMES)


def test_exact_restore_deletes_every_awkward_name(awkward_names_restored_by_creating_them):
    prepared = core.prepare_pull(2, CFG, awkward_names_restored_by_creating_them, exact=True)
    assert sorted(prepared.plan.to_delete) == sorted(AWKWARD_NAMES)
    result = core.pull(2, CFG, awkward_names_restored_by_creating_them, exact=True)
    assert result["refused_deletes"] == []
    assert not any((claude_dir() / name).exists() for name in AWKWARD_NAMES)


@pytest.mark.parametrize("member_name", ["commands/a\\b.md", "commands/note\\", "commands/trailing space.md "])
def test_only_selects_an_awkward_name_exactly(saved_with_awkward_names, member_name):
    selection = RestoreSelection.from_values([member_name], windows=False)
    prepared = core.prepare_pull(1, CFG, saved_with_awkward_names, selection=selection)
    assert prepared.plan.to_overwrite == [member_name]


def test_only_still_treats_a_backslash_as_a_separator_on_windows():
    assert RestoreSelection.from_values(["commands\\demo\\"], windows=True).paths == ("commands/demo/",)
    assert RestoreSelection.from_values(["commands\\demo\\"], windows=False).paths == ("commands\\demo\\",)


def test_undo_reports_a_created_file_it_could_not_remove(isolated_home, monkeypatch):
    from claude_cfg import config as cfg_mod
    from claude_cfg.restore_writer import SafeDeleter

    cfg_mod.save({**CFG, "local": {"path": str(isolated_home / "store")}})
    write_files(claude_dir(), {"settings.json": '{"v": 1}', "commands/new.md": "new"})
    runner = CliRunner()
    assert runner.invoke(app, ["save", "one"]).exit_code == 0
    (claude_dir() / "commands/new.md").unlink()
    assert runner.invoke(app, ["restore", "--point", "1"]).exit_code == 0
    with monkeypatch.context() as patch:
        patch.setattr(SafeDeleter, "may_delete", lambda self, relative_path: False)
        undone = runner.invoke(app, ["undo"])
    assert undone.exit_code == 0, undone.output
    lines = [line for line in undone.output.splitlines() if "Still there" in line]
    assert lines == ["  Still there, undo could not remove these files the pull added: commands/new.md"]
    assert (claude_dir() / "commands/new.md").exists()
