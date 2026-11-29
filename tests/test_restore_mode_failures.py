"""A failing chmod never stops a restore, and saved modes never jump to a case twin.

The verifier's scenario: setting the execute bit on a re-created script
raised an OSError, the restore stopped after that file, the other files
were left unrestored, and undo then listed them as changed since the pull.
"""

import os
import stat
import sys

import pytest
from typer.testing import CliRunner

from claude_cfg import config as cfg_mod
from claude_cfg import core
from claude_cfg import file_modes
from claude_cfg.cli import app, output
from claude_cfg.paths import claude_dir
from claude_cfg.restore_plan import RestorePlan
from claude_cfg.restore_writer import RestoreWriter
from tests.memory_provider import MemoryProvider
from tests.sync_helpers import write_files

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="Windows has no executable bit; modes are left alone there"
)

CFG = {"storage": "local", "tracked": ["CLAUDE.md", "hooks/"]}
runner = CliRunner()


@pytest.fixture(autouse=True)
def wide_console(monkeypatch):
    monkeypatch.setattr(output.console, "width", 300)


class OsWithRefusingChmod:
    """The os module as file_modes sees it, with chmod refused. Everything
    else (backups make their folders private with os.chmod) still works."""

    def __getattr__(self, name):
        return getattr(os, name)

    @staticmethod
    def chmod(path, mode):
        raise PermissionError(1, "Operation not permitted", str(path))


@pytest.fixture
def refusing_chmod(monkeypatch):
    monkeypatch.setattr(file_modes, "os", OsWithRefusingChmod())


def save_two_scripts(provider=None):
    write_files(claude_dir(), {"CLAUDE.md": "# one", "hooks/a.sh": "#!/bin/sh", "hooks/z.sh": "#!/bin/sh"})
    for name in ("hooks/a.sh", "hooks/z.sh"):
        os.chmod(claude_dir() / name, 0o755)
    if provider is not None:
        core.push("one", CFG, provider)


def lose_the_scripts_and_edit():
    (claude_dir() / "hooks/a.sh").unlink()
    (claude_dir() / "hooks/z.sh").unlink()
    write_files(claude_dir(), {"CLAUDE.md": "# edited"})


def test_restore_writes_every_file_when_chmod_fails(refusing_chmod):
    provider = MemoryProvider()
    save_two_scripts(provider)
    lose_the_scripts_and_edit()
    result = core.pull(1, CFG, provider)
    assert result["files_restored"] == 3
    assert result["not_made_executable"] == ["hooks/a.sh", "hooks/z.sh"]
    assert (claude_dir() / "CLAUDE.md").read_text() == "# one"
    assert (claude_dir() / "hooks/z.sh").read_text() == "#!/bin/sh"


def test_cli_names_the_files_in_one_line_and_undo_sees_no_conflict(isolated_home, monkeypatch):
    save_two_scripts()
    cfg_mod.save({**CFG, "local": {"path": str(isolated_home / "store")}})
    assert runner.invoke(app, ["save", "one"]).exit_code == 0
    lose_the_scripts_and_edit()
    # A context, never monkeypatch.undo(): that would also undo the isolated home.
    with monkeypatch.context() as patch:
        patch.setattr(file_modes, "os", OsWithRefusingChmod())
        restored = runner.invoke(app, ["restore", "--point", "1"])
    assert restored.exit_code == 0, restored.output
    lines = [line for line in restored.output.splitlines() if "executable" in line]
    assert lines == ["  Restored, but could not be made executable again: hooks/a.sh, hooks/z.sh"]
    undone = runner.invoke(app, ["undo"])
    assert undone.exit_code == 0, undone.output


def plan_creating(target, relative_path):
    return RestorePlan(
        target_dir=target, tracked_roots=["hooks"], exact=False,
        to_create=[relative_path], content_to_write={relative_path: b"#!/bin/sh"},
    )


def test_case_twin_mode_is_not_used_on_a_case_sensitive_disk(tmp_path):
    target = tmp_path / ".claude"
    target.mkdir()
    writer = RestoreWriter(case_probe=lambda folder: False)
    writer.apply(plan_creating(target, "hooks/run.sh"), {"hooks/RUN.sh": 0o755})
    assert not stat.S_IMODE((target / "hooks/run.sh").stat().st_mode) & stat.S_IXUSR


def test_case_twin_mode_is_used_on_a_disk_that_ignores_case(tmp_path):
    target = tmp_path / ".claude"
    target.mkdir()
    writer = RestoreWriter(case_probe=lambda folder: True)
    writer.apply(plan_creating(target, "hooks/run.sh"), {"Hooks/run.sh": 0o755})
    assert stat.S_IMODE((target / "hooks/run.sh").stat().st_mode) & stat.S_IXUSR


def test_exact_name_never_asks_the_case_probe(tmp_path):
    target = tmp_path / ".claude"
    target.mkdir()

    def no_probe(folder):
        raise AssertionError("an exact name needs no probe")
    RestoreWriter(case_probe=no_probe).apply(plan_creating(target, "hooks/run.sh"), {"hooks/run.sh": 0o755})
    assert stat.S_IMODE((target / "hooks/run.sh").stat().st_mode) & stat.S_IXUSR
