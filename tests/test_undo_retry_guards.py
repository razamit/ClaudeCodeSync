"""A retry of an unfinished undo does not mistake the tool's own state for
an edit, and does not put MCP servers back a second time.

The checker's scenario for the first: after a partial undo, Claude Code
rewrote ``lastUpdated`` in ``plugins/known_marketplaces.json``, a file the
first run had already put back, and the retry reported it as changed since
the restore, because the check that a file is back as before compared bytes
only.
"""

import json
import os
import sys
from contextlib import contextmanager

import pytest

from claude_cfg import core
from claude_cfg.backup_manager import MANIFEST_NAME
from claude_cfg.paths import backups_dir, claude_dir
from tests.fake_command_runner import RecordingRunner
from tests.mcp_fixtures import MCP_CFG, remote_server, write_claude_json
from tests.memory_provider import MemoryProvider
from tests.sync_helpers import write_files

pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0,
    reason="needs POSIX permissions that the user cannot override",
)

MARKETPLACES = "plugins/known_marketplaces.json"
CFG = {"storage": "local", "tracked": ["commands/", MARKETPLACES]}


@contextmanager
def read_only_file(path):
    os.chmod(path, 0o444)
    try:
        yield
    finally:
        os.chmod(path, 0o644)


def marketplaces(source: str, stamp: str) -> str:
    return json.dumps({"acme": {"source": source, "lastUpdated": stamp}})


def backup_manifest() -> dict:
    (folder,) = [p for p in backups_dir().iterdir() if p.is_dir()]
    return json.loads((folder / MANIFEST_NAME).read_text())


def test_a_retry_accepts_a_put_back_file_claude_code_refreshed_since():
    provider = MemoryProvider()
    write_files(claude_dir(), {"commands/a.md": "a one", MARKETPLACES: marketplaces("one", "t1")})
    core.push("one", CFG, provider)
    write_files(claude_dir(), {"commands/a.md": "a two", MARKETPLACES: marketplaces("two", "t2")})
    core.push("two", CFG, provider)
    core.pull(1, CFG, provider)
    with read_only_file(claude_dir() / "commands/a.md"):
        first = core.undo()
    assert first.not_put_back == ["commands/a.md"] and first.restored == [MARKETPLACES]

    write_files(claude_dir(), {MARKETPLACES: marketplaces("two", "t3")})
    again = core.undo()
    assert again.overridden_changes == [] and again.restored == ["commands/a.md"]
    assert (claude_dir() / MARKETPLACES).read_text() == marketplaces("two", "t3")
    assert backup_manifest()["undone_at"] is not None


def test_a_retry_after_the_mcp_servers_were_put_back_does_not_put_them_back_again():
    provider = MemoryProvider()
    write_files(claude_dir(), {"CLAUDE.md": "# one"})
    write_claude_json({"changed": remote_server("https://snap")})
    core.push("one", MCP_CFG, provider)
    write_claude_json({"changed": remote_server("https://local")})
    write_files(claude_dir(), {"CLAUDE.md": "# edited"})
    core.pull(None, MCP_CFG, provider, command_runner=RecordingRunner())
    first_runner = RecordingRunner()
    with read_only_file(claude_dir() / "CLAUDE.md"):
        first = core.undo(command_runner=first_runner)
    assert first.not_put_back == ["CLAUDE.md"] and first_runner.calls
    assert backup_manifest()["mcp_reverted_at"] is not None

    retry_runner = RecordingRunner()
    again = core.undo(command_runner=retry_runner)
    assert again.restored == ["CLAUDE.md"] and again.mcp_result is None
    assert retry_runner.calls == []
    assert backup_manifest()["undone_at"] is not None
